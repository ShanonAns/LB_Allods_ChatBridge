using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Text;
using System.Text.RegularExpressions;
using System.Threading.Tasks;

namespace ChatBridgeReturn {
public sealed class ChatObjectSpan {
    public int Start,Length,ObjectKind;public string Value,Color;
    public long ItemId,CapturedWorldMs,CapturedPlayMs;public bool HasInteractionMetadata;
}
// Only the capture event supplies object ranges. Player text is never parsed as
// executable markup, and equipment names never go to a translation provider.
public static class ChatObjects {
    public const int MaximumMetadataLength=4096;
    public const long MaximumSafeInteger=9007199254740991L;
    static readonly Regex Entry=new Regex(@"\A([1-9][0-9]{0,3}),([1-9][0-9]{0,3}),([0-9A-Fa-f]{8})(?:,([0-9]{1,16}),([0-9]{1,16}),([0-9]{1,16})(?:,([12]))?)?\z");
    static readonly HashSet<string> Colors=new HashSet<string>(StringComparer.Ordinal) {
        "00000000","FF999999","FFDCDCDC","FF00E526","FF2080FF","FFC040FF","FFFF8000","FF00FFD2","FFE0FF40","FFFB5EAD","FFFFD778"
    };
    static bool TryInteractionValue(string text,out long value) {
        value=0;if(text.Length>1&&text[0]=='0')return false;
        return Int64.TryParse(text,NumberStyles.None,CultureInfo.InvariantCulture,out value)&&value<=MaximumSafeInteger;
    }
    public static bool TryRead(string text,string metadata,out List<ChatObjectSpan> result) {
        result=new List<ChatObjectSpan>();if(String.IsNullOrEmpty(metadata))return true;
        if(text==null||metadata.Length>MaximumMetadataLength)return false;
        byte[] bytes;try {bytes=Bridge.GameDraftEncoding.GetBytes(text);}catch(EncoderFallbackException) {return false;}
        string[] entries=metadata.Split(';');if(entries.Length>32)return false;int previousEnd=0;
        foreach(string entry in entries) {
            Match m=Entry.Match(entry);if(!m.Success)return false;
            int start=Int32.Parse(m.Groups[1].Value,CultureInfo.InvariantCulture)-1,length=Int32.Parse(m.Groups[2].Value,CultureInfo.InvariantCulture);
            string color=m.Groups[3].Value.ToUpperInvariant();bool interaction=m.Groups[4].Success;int objectKind=m.Groups[7].Success?Int32.Parse(m.Groups[7].Value,CultureInfo.InvariantCulture):1;long itemId=0,world=0,play=0;
            if(interaction&&(!TryInteractionValue(m.Groups[4].Value,out itemId)||!TryInteractionValue(m.Groups[5].Value,out world)||!TryInteractionValue(m.Groups[6].Value,out play)))return false;
            if((itemId!=0||world!=0||play!=0)&&(itemId<=0||world<play))return false;
            if(start<previousEnd||length<1||start>bytes.Length-length||!Colors.Contains(color))return false;
            try {
                int at=Bridge.GameDraftEncoding.GetCharCount(bytes,0,start);
                string value=Bridge.GameDraftEncoding.GetString(bytes,start,length);
                Bridge.GameDraftEncoding.GetCharCount(bytes,start+length,bytes.Length-start-length);
                if(!(value.StartsWith("【物品：",StringComparison.Ordinal)||value.StartsWith("【成就：",StringComparison.Ordinal))||!value.EndsWith("】",StringComparison.Ordinal))return false;
                if((itemId!=0||world!=0||play!=0)&&!value.StartsWith(objectKind==2?"【成就：":"【物品：",StringComparison.Ordinal))return false;
                if(objectKind==2&&!value.StartsWith("【成就：",StringComparison.Ordinal))return false;
                result.Add(new ChatObjectSpan{Start=at,Length=value.Length,Value=value,Color=color,ObjectKind=objectKind,ItemId=itemId,CapturedWorldMs=world,CapturedPlayMs=play,HasInteractionMetadata=interaction});
            }catch(DecoderFallbackException) {return false;}
            previousEnd=start+length;
        }
        return true;
    }
    public static List<ChatObjectSpan> Read(string text,string metadata) {
        List<ChatObjectSpan> spans;if(!TryRead(text,metadata,out spans))throw new IOException("聊天物品信息无效，未发布本条消息。");return spans;
    }
    public static bool HasObjects(Row row) {return !String.IsNullOrEmpty(row.objects)&&Read(row.original,row.objects).Count>0;}
    public static string Encode(string text,IList<ChatObjectSpan> spans) {
        var entries=new List<string>();foreach(var span in spans) {
            int start=Bridge.GameDraftEncoding.GetByteCount(text.Substring(0,span.Start))+1,length=Bridge.GameDraftEncoding.GetByteCount(text.Substring(span.Start,span.Length));
            string entry=start.ToString(CultureInfo.InvariantCulture)+","+length.ToString(CultureInfo.InvariantCulture)+","+span.Color;
            if(span.ObjectKind==2||span.HasInteractionMetadata||span.ItemId!=0||span.CapturedWorldMs!=0||span.CapturedPlayMs!=0)entry+=","+span.ItemId.ToString(CultureInfo.InvariantCulture)+","+span.CapturedWorldMs.ToString(CultureInfo.InvariantCulture)+","+span.CapturedPlayMs.ToString(CultureInfo.InvariantCulture);
            if(span.ObjectKind==2)entry+=",2";
            entries.Add(entry);
        }return String.Join(";",entries.ToArray());
    }
    public static string Slice(string text,IList<ChatObjectSpan> spans,int start,int length) {
        var selected=new List<ChatObjectSpan>();foreach(var span in spans)if(span.Start>=start&&span.Start+span.Length<=start+length)selected.Add(new ChatObjectSpan{Start=span.Start-start,Length=span.Length,Color=span.Color,ObjectKind=span.ObjectKind,ItemId=span.ItemId,CapturedWorldMs=span.CapturedWorldMs,CapturedPlayMs=span.CapturedPlayMs,HasInteractionMetadata=span.HasInteractionMetadata});
        return Encode(text.Substring(start,length),selected);
    }
    public static bool NeedsTranslation(string text) {
        if(TranslationLanguage.IncomingSource(text)==null)return false;
        // Counts/prices after a link are data, not a sentence. In particular a
        // provider may return "x3" unchanged, which is a valid local display.
        return !Regex.IsMatch(text.Trim(),@"\A(?:[xх×]\s*\d+|\d+(?:[.,]\d+)?\s*(?:[xх×gskkmкмзс]|gold|silver|copper))\z",RegexOptions.IgnoreCase);
    }
    public static bool CanCompleteLocally(Row row,Predicate<string> local) {
        var spans=Read(row.original,row.objects);int at=0;
        if(spans.Count==0)return !NeedsTranslation(row.original)||local(row.original);
        foreach(var span in spans) {string prose=row.original.Substring(at,span.Start-at);if(NeedsTranslation(prose)&&!local(prose.Trim()))return false;at=span.Start+span.Length;}
        string tail=row.original.Substring(at);return !NeedsTranslation(tail)||local(tail.Trim());
    }
    static async Task<string> TranslatePart(string value,Func<string,Task<string>> translate) {
        if(!NeedsTranslation(value))return value;
        int start=0,end=value.Length;while(start<end&&Char.IsWhiteSpace(value[start]))start++;while(end>start&&Char.IsWhiteSpace(value[end-1]))end--;
        string translated=await translate(value.Substring(start,end-start));
        // Match the established display encoding before calculating byte offsets.
        translated=Bridge.GameEncoding.GetString(Bridge.GameEncoding.GetBytes(translated));
        return value.Substring(0,start)+translated+value.Substring(end);
    }
    public static async Task Translate(Row row,Func<string,Task<string>> translate) {
        var spans=Read(row.original,row.objects);
        if(spans.Count==0) {row.chinese=await translate(row.original);row.translatedObjects=null;return;}
        var output=new StringBuilder();var translated=new List<ChatObjectSpan>();int at=0;
        foreach(var span in spans) {
            output.Append(await TranslatePart(row.original.Substring(at,span.Start-at),translate));
            translated.Add(new ChatObjectSpan{Start=output.Length,Length=span.Length,Color=span.Color,ObjectKind=span.ObjectKind,ItemId=span.ItemId,CapturedWorldMs=span.CapturedWorldMs,CapturedPlayMs=span.CapturedPlayMs,HasInteractionMetadata=span.HasInteractionMetadata});output.Append(span.Value);at=span.Start+span.Length;
        }
        output.Append(await TranslatePart(row.original.Substring(at),translate));string text=output.ToString();
        if(text.Length>Math.Max(2500,row.original.Length)||Bridge.GameEncoding.GetByteCount(text)>8000)throw new IOException("译文过长，未发布本次结果。");
        row.chinese=text;row.translatedObjects=Encode(row.chinese,translated);
    }
}
}
