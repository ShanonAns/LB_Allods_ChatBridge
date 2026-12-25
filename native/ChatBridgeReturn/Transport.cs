using System;
using System.Collections.Generic;
using System.IO;
using System.Security.Cryptography;
using System.Text;
using System.Text.RegularExpressions;

namespace ChatBridgeReturn {
public sealed class CaptureEvent {
    public int Channel; public string Id; public Row Row;
}
public sealed class ServiceStatus {
    public string State,Message;
}
public sealed class ProviderSwitchRequest {
    static readonly Regex Wire=new Regex(@"CBRETURN\|PROVIDER\|(?<revision>[A-Za-z0-9_-]{1,80})\|(?<provider>[a-z]+)(?:\|(?<id>[a-f0-9]{32}))?[ \t\r]*$",RegexOptions.Compiled);
    public string RequestId,Revision,Provider;
    public static bool TryRead(string line,out ProviderSwitchRequest result) {
        result=null;if(line==null||line.Length>512)return false;var match=Wire.Match(line);
        if(!match.Success||Array.IndexOf(TranslationServices.ProviderIds,match.Groups["provider"].Value)<0)return false;
        result=new ProviderSwitchRequest {RequestId=match.Groups["id"].Success?match.Groups["id"].Value:null,Revision=match.Groups["revision"].Value,Provider=match.Groups["provider"].Value};return true;
    }
}
public sealed class ComposeStatus {
    public string Id,State,Language,Message,Input,DraftRevision;
}
public sealed class ComposeRequest {
    static readonly Regex Wire=new Regex(@"CBRETURN\|COMPOSE\|(?<id>[a-f0-9]{32})\|(?<language>ru|en)\|(?<revision>[A-Za-z0-9]{1,80})\|(?<text>[A-Fa-f0-9]{2,6000})[ \t\r]*$",RegexOptions.Compiled);
    public string Id,Language,Revision,Input,Root;public int Epoch;public DateTime ReceivedUtc;
    public static string ValidateInput(string value) {
        if(String.IsNullOrWhiteSpace(value)||value.Length>1500||value.TrimStart().StartsWith("/",StringComparison.Ordinal))throw new IOException("请输入 1 至 1500 字的单行聊天正文，频道请在游戏内选择。");
        for(int i=0;i<value.Length;i++) {
            var category=System.Globalization.CharUnicodeInfo.GetUnicodeCategory(value,i);
            if(Char.IsControl(value[i])||Char.IsSurrogate(value[i])||category==System.Globalization.UnicodeCategory.Format||category==System.Globalization.UnicodeCategory.LineSeparator||category==System.Globalization.UnicodeCategory.ParagraphSeparator)throw new IOException("聊天正文不能含换行或不可见控制字符。");
        }
        try {
            byte[] encoded=Bridge.GameDraftEncoding.GetBytes(value);if(encoded.Length>3000)throw new IOException("聊天正文太长，请缩短后重试。");
            for(int i=0;i<encoded.Length;i++)if(encoded[i]>=128) {
                if(encoded[i]<129||encoded[i]>254||i+1>=encoded.Length||encoded[i+1]<64||encoded[i+1]>254||encoded[i+1]==127)throw new IOException("游戏编码不支持这段文字，请移除特殊符号后重试。");i++;
            }
        }
        catch(EncoderFallbackException) {throw new IOException("游戏编码不支持这段文字，请移除表情或特殊符号后重试。");}
        return value.Trim();
    }
    public static bool TryRead(string line,out ComposeRequest result) {
        result=null;if(line==null||line.Length>6400)return false;var match=Wire.Match(line);if(!match.Success)return false;
        try {
            string hex=match.Groups["text"].Value;if(hex.Length%2!=0)return false;byte[] bytes=new byte[hex.Length/2];
            for(int i=0;i<bytes.Length;i++)bytes[i]=Convert.ToByte(hex.Substring(i*2,2),16);
            string decoded=Bridge.GameDraftEncoding.GetString(bytes);
            if(!String.Equals(Bridge.HexDraft(decoded),hex,StringComparison.OrdinalIgnoreCase))return false;
            result=new ComposeRequest {Id=match.Groups["id"].Value,Language=match.Groups["language"].Value,Revision=match.Groups["revision"].Value,Input=ValidateInput(decoded),ReceivedUtc=DateTime.UtcNow};return true;
        }catch(IOException) {return false;}catch(ArgumentException) {return false;}catch(FormatException) {return false;}
    }
}
public static class CaptureProtocol {
    static readonly Regex Current = new Regex(@"CBRETURN\|(?<kind>CHAT2|SEEN2)\|(?<session>[A-Za-z0-9_-]{1,80})\|(?<seq>\d{1,12})\|(?<channel>-?\d{1,9})(?:\|(?<who>[A-Fa-f0-9]{0,480})\|(?<text>[A-Fa-f0-9]{2,16000}))?\s*$", RegexOptions.Compiled);
    static readonly Regex Objects = new Regex(@"CBRETURN\|(?<kind>CHAT3|CHAT4)\|(?<session>[A-Za-z0-9_-]{1,80})\|(?<seq>\d{1,12})\|(?<channel>-?\d{1,9})\|(?<who>[A-Fa-f0-9]{0,480})\|(?<text>[A-Fa-f0-9]{2,16000})\|(?<objects>[0-9A-Fa-f,;]{1,4096})[ \t\r]*$",RegexOptions.Compiled);
    static readonly Regex Timestamped = new Regex(@"CBRETURN\|CHAT5\|(?<session>[A-Za-z0-9_-]{1,80})\|(?<seq>\d{1,12})\|(?<channel>-?\d{1,9})\|(?<capturedAtMs>[0-9]{1,16})\|(?<who>[A-Fa-f0-9]{0,480})\|(?<text>[A-Fa-f0-9]{2,16000})\|(?<objects>[0-9A-Fa-f,;]{0,4096})[ \t\r]*$",RegexOptions.Compiled);
    static readonly Regex Identified = new Regex(@"CBRETURN\|CHAT6\|(?<session>[A-Za-z0-9_-]{1,80})\|(?<seq>\d{1,12})\|(?<channel>-?\d{1,9})\|(?<capturedAtMs>[0-9]{1,16})\|(?<who>[A-Fa-f0-9]{0,480})\|(?<text>[A-Fa-f0-9]{2,16000})\|(?<objects>[0-9A-Fa-f,;]{0,4096})\|(?<direction>in|out|none)\|(?<recipient>[A-Fa-f0-9]{0,480})\|(?<shard>[A-Fa-f0-9]{0,480})\|(?<senderUnique>[A-Fa-f0-9]{0,512})\|(?<recipientUnique>[A-Fa-f0-9]{0,512})\|(?<messageKind>whisper|player|system|npc|combat)(?:\|(?<gameSession>[A-Fa-f0-9]{0,512})(?:\|(?<nativeStyle>[a-z][a-z0-9_]{0,79})(?:\|(?<nativeClass>LogColor[A-Za-z]{1,24}))?|\|\|(?<nativeClass>LogColor[A-Za-z]{1,24}))?)?[ \t\r]*$",RegexOptions.Compiled);
    static readonly Regex Legacy = new Regex(@"CBRETURN\|CHAT\|(-?\d{1,9})\|([A-Fa-f0-9]{0,480})\|([A-Fa-f0-9]{2,16000})\s*$", RegexOptions.Compiled);
    public static bool IsNativeStyleKey(string value) {return value!=null&&Regex.IsMatch(value,@"\A[a-z][a-z0-9_]{0,79}\z");}
    // Native templates may set an explicit class independently of their filter.
    // Keep those two facts separate; never turn arbitrary text into a selector.
    public static bool IsNativeClass(string value) {
        switch(value) {
            case "LogColorBlack":case "LogColorBlue":case "LogColorBrown":case "LogColorCian":case "LogColorCyan":case "LogColorGold":
            case "LogColorGreen":case "LogColorLightGreen":case "LogColorLightRed":case "LogColorMagenta":case "LogColorOrange":case "LogColorPink":
            case "LogColorRed":case "LogColorSlateBlue":case "LogColorViolet":case "LogColorWhite":case "LogColorYellow":return true;
            default:return false;
        }
    }
    public static bool TryRead(string line, out CaptureEvent result) {
        result=null;if(line==null||line.Length>26000)return false;int channel;var identified=Identified.Match(line);var timed=identified.Success?identified:Timestamped.Match(line);var rich=timed.Success?timed:Objects.Match(line);if(line.Length>22000&&!identified.Success)return false;
        if(rich.Success&&Int32.TryParse(rich.Groups["channel"].Value,out channel)) {
            try {
                long capturedAtMs=0;if(timed.Success&&!Bridge.TryCapturedAt(timed.Groups["capturedAtMs"].Value,out capturedAtMs))return false;
                var row=new Row{channel=channel,capturedAtMs=capturedAtMs,who=Bridge.Unhex(rich.Groups["who"].Value),original=Bridge.Unhex(rich.Groups["text"].Value),objects=rich.Groups["objects"].Value,automatic=true};
                List<ChatObjectSpan> spans;if(!ChatObjects.TryRead(row.original,row.objects,out spans)||(!timed.Success&&spans.Count==0))return false;
                bool interactiveFormat=timed.Success||rich.Groups["kind"].Value=="CHAT4";foreach(var span in spans)if(span.HasInteractionMetadata!=interactiveFormat)return false;
                if(identified.Success) {
                    row.direction=identified.Groups["direction"].Value;row.recipient=Bridge.Unhex(identified.Groups["recipient"].Value);row.shard=Bridge.Unhex(identified.Groups["shard"].Value);row.senderUnique=Bridge.Unhex(identified.Groups["senderUnique"].Value);row.recipientUnique=Bridge.Unhex(identified.Groups["recipientUnique"].Value);row.kind=identified.Groups["messageKind"].Value;row.session=Bridge.Unhex(identified.Groups["gameSession"].Value);row.nativeStyle=identified.Groups["nativeStyle"].Success?identified.Groups["nativeStyle"].Value:null;
                    if(identified.Groups["nativeClass"].Success) {row.nativeClass=identified.Groups["nativeClass"].Value;if(!IsNativeClass(row.nativeClass))return false;}
                    foreach(string field in new[]{row.recipient,row.shard,row.senderUnique,row.recipientUnique,row.session})if(Regex.IsMatch(field,@"[\p{Cc}\p{Cf}\p{Zl}\p{Zp}]"))return false;
                }
                row.sourceId=rich.Groups["session"].Value+":"+rich.Groups["seq"].Value;
                result=new CaptureEvent{Channel=channel,Id=row.sourceId,Row=row};return true;
            }catch(FormatException) {return false;}
        }
        var m=Current.Match(line);
        if(m.Success && Int32.TryParse(m.Groups["channel"].Value,out channel)) {
            bool payload=m.Groups["kind"].Value=="CHAT2";
            if(payload && !m.Groups["text"].Success) return false;
            if(!payload && m.Groups["text"].Success) return false;
            try { result=new CaptureEvent {Channel=channel,Id=m.Groups["session"].Value+":"+m.Groups["seq"].Value,
                Row=payload ? new Row {channel=channel,who=Bridge.Unhex(m.Groups["who"].Value),original=Bridge.Unhex(m.Groups["text"].Value),automatic=true} : null};
                return true; } catch(FormatException) {return false;}
        }
        m=Legacy.Match(line);
        if(!m.Success || !Int32.TryParse(m.Groups[1].Value,out channel)) return false;
        try { result=new CaptureEvent {Channel=channel,Row=new Row {channel=channel,who=Bridge.Unhex(m.Groups[2].Value),original=Bridge.Unhex(m.Groups[3].Value),automatic=true}}; return true; }
        catch(FormatException) {return false;}
    }
    public static string ChannelName(int channel) {
        if(channel==-10001) return "玩家动作";
        if(channel==-10002) return "游戏公告";
        if(channel==-10003) return "NPC 说话";
        if(channel==-10004) return "NPC 剧情";
        if(channel==-10005) return "NPC 私聊";
        if(channel==-10006) return "NPC 呼喊";
        switch(channel) {
            case -10100:return "系统通知";case -10101:return "日常进展";case -10102:return "物品";
            case -10103:return "好友";case -10104:return "交易";case -10105:return "任务";
            case -10106:return "队伍提示";case -10107:return "团队提示";case -10108:return "公会提示";
            case -10109:return "公会金库";case -10110:return "训练";case -10111:return "插件";
            case -10112:return "警告";case -10113:return "错误";
            case -10200:return "战斗记录";case -10201:return "星界战斗";
        }
        if(IsSystemChannel(channel))return "系统（编号 "+channel+"）";
        if(IsCombatChannel(channel))return "战斗（编号 "+channel+"）";
        return "其他聊天（编号 "+channel+"）";
    }
    public static bool IsNpcChannel(int channel) {return channel<=-10003&&channel>=-10006;}
    public static bool IsSystemChannel(int channel) {return channel==-10002||channel<=-10100&&channel>=-10199;}
    public static bool IsCombatChannel(int channel) {return channel<=-10200&&channel>=-10299;}
    public static bool IsDisplayOnlyChannel(int channel) {return IsNpcChannel(channel)||IsSystemChannel(channel)||IsCombatChannel(channel);}
}
public static class TranslationLanguage {
    static readonly Regex Markup=new Regex(@"<[^>]*>|https?://\S+|www\.\S+",RegexOptions.Compiled|RegexOptions.IgnoreCase);
    static readonly Regex Objects=new Regex(@"\[[^\]\r\n]*\]|【[^】\r\n]*】|《[^》\r\n]*》",RegexOptions.Compiled);
    static readonly Regex LatinWords=new Regex(@"[A-Za-z]+(?:'[A-Za-z]+)?",RegexOptions.Compiled);
    static readonly HashSet<string> EnglishSignals=new HashSet<string>(StringComparer.OrdinalIgnoreCase) {
        "i","you","we","they","he","she","it","is","are","am","was","were","have","has","do","does","did","can","could","will","would","should","please","where","when","what","why","how","need","want","help","looking","join","thanks","thank","hello","sorry","wait","come","follow","don't","cannot"
    };
    // An acronym in Chinese prose is not foreign speech by itself. Intent and
    // an ordinary game word together distinguish "LFM astral" from "LFG 组队".
    static readonly HashSet<string> GameIntents=new HashSet<string>(StringComparer.OrdinalIgnoreCase) {
        "lfg","lfm","wts","wtb","wtt","pls","plz"
    };
    static readonly HashSet<string> GameSpeechWords=new HashSet<string>(StringComparer.OrdinalIgnoreCase) {
        "astral","mount","tank","heal","healer","raid","party","group","guild","invite","support","dungeon","heroic","quest","gear","gold","trade","sell","buy","selling","buying","price"
    };
    static readonly HashSet<string> GameAcronyms=new HashSet<string>(StringComparer.OrdinalIgnoreCase) {
        "hp","mp","dps","hps","npc","pvp","pve","aoe","dot","hot","cc","dd","gs","ilvl","lvl","lfg","lfm","wts","wtb","wtt","pls","plz","pst","afk","brb","gg","wp","xp","exp","cd","gcd","tp","fps","ping","ms"
    };
    static bool Han(int value) {return value>=0x3400&&value<=0x9FFF||value>=0xF900&&value<=0xFAFF||value>=0x20000&&value<=0x323AF;}
    static int Scalar(string value,int index) {return Char.IsSurrogatePair(value,index)?Char.ConvertToUtf32(value,index):value[index];}
    // Script eligibility only: ASCII words are English candidates, not proof of
    // language. Unknown scripts stay visible locally rather than consume quota.
    public static string IncomingSource(string value) {
        if(String.IsNullOrWhiteSpace(value)||ShouldSkipChinese(value))return null;
        string visible;try {visible=Markup.Replace(value," ").Normalize(NormalizationForm.FormC);}catch(ArgumentException) {return null;}
        bool russian=false,english=false;
        for(int i=0;i<visible.Length;i++) {
            int scalar=Scalar(visible,i);
            if(Char.IsLetter(visible,i)) {
                if(scalar>='A'&&scalar<='Z'||scalar>='a'&&scalar<='z')english=true;
                else if(scalar>=0x0410&&scalar<=0x044F||scalar==0x0401||scalar==0x0451)russian=true;
                else if(!Han(scalar))return null;
            }
            if(Char.IsSurrogatePair(visible,i))i++;
        }
        return russian?"ru":english?"en":null;
    }
    // A conservative heuristic, not a language detector: Chinese names do not suppress foreign speech.
    public static bool ShouldSkipChinese(string value) {
        if(String.IsNullOrWhiteSpace(value))return false;
        string visible=Markup.Replace(value," " );bool containsHan=false;
        for(int i=0;i<visible.Length;i++) {int scalar=Scalar(visible,i);if(Han(scalar))containsHan=true;if(Char.IsSurrogatePair(visible,i))i++;}
        if(!containsHan)return false;
        string prose=Objects.Replace(visible," " );int han=0;
        for(int i=0;i<prose.Length;i++) {
            int scalar=Scalar(prose,i);
            if(Han(scalar))han++;
            else if(Char.IsLetter(prose,i)&&!(scalar>='A'&&scalar<='Z'||scalar>='a'&&scalar<='z'))return false;
            if(Char.IsSurrogatePair(prose,i))i++;
        }
        var words=LatinWords.Matches(prose);
        // Object names and labels are not Chinese prose. A short foreign body
        // must remain eligible exactly as it is without a linked object.
        if(han==0&&words.Count>0)return false;
        bool signal=false,gameIntent=false,gameWord=false;int letters=0,proseWords=0,proseLetters=0;
        foreach(Match word in words) {
            letters+=word.Length;if(EnglishSignals.Contains(word.Value))signal=true;
            if(GameIntents.Contains(word.Value))gameIntent=true;
            if(GameSpeechWords.Contains(word.Value))gameWord=true;
            if(!GameAcronyms.Contains(word.Value)) {proseWords++;proseLetters+=word.Length;}
        }
        if(signal&&(words.Count>=2||letters>=5))return false;
        if(gameIntent&&gameWord)return false;
        if(proseWords>=4&&proseLetters>han)return false;
        return true;
    }
}
public sealed class ChatBuffer {
    const int MaximumObservedChannels=64,MaximumReadyRows=200;
    readonly LinkedList<Row> pending=new LinkedList<Row>();
    readonly Queue<Row> ready=new Queue<Row>();
    readonly HashSet<string> recent=new HashSet<string>(); readonly Queue<string> order=new Queue<string>();
    readonly HashSet<string> displayedIds=new HashSet<string>(StringComparer.Ordinal);readonly Queue<string> displayedOrder=new Queue<string>();
    public readonly SortedDictionary<int,long> Channels=new SortedDictionary<int,long>();
    public int Capacity=200;public long OrderSequence;
    // Translation eligibility is separate from reception and original display.
    // Every non-reserved signed player channel remains eligible.
    public bool AcceptsChannel(int channel) {return !CaptureProtocol.IsDisplayOnlyChannel(channel);}
    public long Received, Payloads, Filtered, ChineseSkipped, ContentFiltered, Dropped, Paused, Translated, Failed, Retries,Displayed,DisplayUpdatesDropped;
    public int Count {get {return pending.Count;}}
    public int ReadyCount {get {return ready.Count;}}
    public int OldestWaitSeconds(DateTime nowUtc) {
        if(pending.Count==0)return 0;DateTime entered=pending.First.Value.queuedUtc;
        if(entered==DateTime.MinValue)return 0;double seconds=(nowUtc.ToUniversalTime()-entered.ToUniversalTime()).TotalSeconds;
        return (int)Math.Max(0,Math.Min(359999,Math.Floor(seconds)));
    }
    public void MarkChannelFiltered() {ContentFiltered++;Filtered++;}
    public static bool IsOriginalOnly(Row row) {
        return CaptureProtocol.IsDisplayOnlyChannel(row.channel)||ChatObjects.CanCompleteLocally(row,delegate(string prose) {return false;});
    }
    static string StableId(string source,int start) {
        using(var hash=SHA256.Create()) {byte[] bytes=hash.ComputeHash(Encoding.UTF8.GetBytes(source+":"+start.ToString(System.Globalization.CultureInfo.InvariantCulture)));var result=new StringBuilder("msg-");foreach(byte value in bytes)result.Append(value.ToString("x2"));return result.ToString();}
    }
    void QueueDisplay(Row row) {
        Row snapshot=row.Clone();
        if(snapshot.translationState!="ready") {snapshot.chinese=snapshot.original;snapshot.translatedObjects=snapshot.objects;}
        // Coalesce status changes before publication; snapshots never alias the
        // translator's mutable work row and retain the same original identity.
        int count=ready.Count;while(count-->0) {Row previous=ready.Dequeue();if(String.IsNullOrEmpty(snapshot.id)||previous.id!=snapshot.id)ready.Enqueue(previous);}
        if(ready.Count>=MaximumReadyRows) {Row removed=ready.Dequeue();DisplayUpdatesDropped++;if(removed.translationState=="original")Dropped++;}
        ready.Enqueue(snapshot);
    }
    void QueueOriginal(Row row) {
        row.chinese=row.original;row.translatedObjects=row.objects;row.translationState="original";
        if(row.order<=0)row.order=++OrderSequence;
        QueueDisplay(row);
    }
    public void MarkTranslationState(Row row,string state) {
        if(row==null)return;if(state!="pending"&&state!="failed"&&state!="dropped"&&state!="paused"&&state!="ready")throw new ArgumentException("Unknown translation state.","state");
        row.translationState=state;QueueDisplay(row);
    }
    public List<Row> ReadyRows() {return new List<Row>(ready);}
    public void RemoveReadyRows(ISet<string> ids) {
        if(ids==null||ids.Count==0||ready.Count==0)return;
        int count=ready.Count;while(count-->0) {Row row=ready.Dequeue();if(row==null||!ids.Contains(row.id))ready.Enqueue(row);}
    }
    public void CompleteReady(int count) {while(count-->0&&ready.Count>0) {Row row=ready.Dequeue();if(String.IsNullOrEmpty(row.id))Displayed++;else if(displayedIds.Add(row.id)) {Displayed++;displayedOrder.Enqueue(row.id);if(displayedOrder.Count>2048)displayedIds.Remove(displayedOrder.Dequeue());}}}
    public void RetainOriginal(Row row) {QueueOriginal(row);}
    public bool Observe(CaptureEvent item,bool enabled) {
        if(item.Id!=null) {
            if(!recent.Add(item.Id)) return false;
            order.Enqueue(item.Id);if(order.Count>2048) recent.Remove(order.Dequeue());
        }
        Received++;if(!Channels.ContainsKey(item.Channel)&&Channels.Count<MaximumObservedChannels)Channels[item.Channel]=0;if(Channels.ContainsKey(item.Channel))Channels[item.Channel]++;
        if(item.Row==null || !enabled) {Paused++;return true;}
        Payloads++;
        string original=item.Row.original;
        if(String.IsNullOrWhiteSpace(original)) {Filtered++;return true;}
        var objectSpans=ChatObjects.Read(original,item.Row.objects);
        bool originalOnly=CaptureProtocol.IsDisplayOnlyChannel(item.Channel)||IsOriginalOnly(item.Row);
        if(originalOnly&&!CaptureProtocol.IsDisplayOnlyChannel(item.Channel)&&TranslationLanguage.ShouldSkipChinese(original))ChineseSkipped++;
        string source=item.Id??("legacy-"+Guid.NewGuid().ToString("N"));string session=item.Row.session??"";
        // Split long input without splitting UTF-16 pairs or protected objects.
        for(int start=0;start<original.Length;) {
            int length=Math.Min(1500,original.Length-start);
            foreach(var span in objectSpans)if(span.Start<start+length&&span.Start+span.Length>start+length) {length=span.Start>start?span.Start-start:span.Length;break;}
            if(start+length<original.Length && Char.IsHighSurrogate(original[start+length-1])) length--;
            var row=item.Row.Clone();row.id=StableId(source,start);row.sourceId=source;row.session=session;row.capturedAtMs=item.Row.capturedAtMs;row.original=original.Substring(start,length);row.objects=ChatObjects.Slice(original,objectSpans,start,length);row.channel=item.Channel;row.automatic=true;row.order=++OrderSequence;row.queuedUtc=DateTime.UtcNow;
            if(originalOnly)QueueOriginal(row);
            else if(pending.Count>=Capacity) {Dropped++;MarkTranslationState(row,"dropped");}
            else {pending.AddLast(row);MarkTranslationState(row,"pending");}
            start+=length;
        }
        return true;
    }
    public Row Take() {
        while(pending.Count>0) {var row=pending.First.Value;pending.RemoveFirst();if(IsOriginalOnly(row)) {QueueOriginal(row);continue;}return row;}
        return null;
    }
    public Row TakeMatching(Predicate<Row> predicate) {
        var node=pending.First;while(node!=null) {var following=node.Next;Row row=node.Value;
            if(IsOriginalOnly(row)) {pending.Remove(node);QueueOriginal(row);}
            else if(predicate(row)) {pending.Remove(node);return row;}node=following;
        }return null;
    }
    public void Retry(Row row) {
        if(IsOriginalOnly(row)) {QueueOriginal(row);return;}
        if(row.attempts>=2) {Failed++;MarkTranslationState(row,"failed");return;}
        if(pending.Count>=Capacity) {Failed++;Dropped++;MarkTranslationState(row,"dropped");return;}
        row.attempts++;Retries++;if(row.queuedUtc==DateTime.MinValue)row.queuedUtc=DateTime.UtcNow;pending.AddFirst(row);
    }
    public int RecoverPersistedRows(IList<Row> persisted,Predicate<Row> allowed,DateTime nowUtc) {
        if(persisted==null||allowed==null||Capacity<1||pending.Count>=Capacity)return 0;
        var queuedIds=new HashSet<string>(StringComparer.Ordinal);foreach(Row queued in pending)if(queued!=null&&!String.IsNullOrEmpty(queued.id))queuedIds.Add(queued.id);
        var candidates=new List<Row>();var seen=new HashSet<string>(StringComparer.Ordinal);
        foreach(Row row in persisted) {
            if(row==null||String.IsNullOrEmpty(row.id)||!System.Text.RegularExpressions.Regex.IsMatch(row.id,@"\A[A-Za-z0-9_-]{1,96}\z")||!seen.Add(row.id)||queuedIds.Contains(row.id))continue;
            if(row.translationState!="failed"&&row.translationState!="paused"&&row.translationState!="dropped")continue;
            if(!AcceptsChannel(row.channel)||IsOriginalOnly(row)||!allowed(row))continue;
            candidates.Add(row);
        }
        candidates.Sort(delegate(Row left,Row right) {int byOrder=left.order.CompareTo(right.order);return byOrder!=0?byOrder:String.CompareOrdinal(left.id,right.id);});
        int added=0;var recoveredIds=new HashSet<string>(StringComparer.Ordinal);
        foreach(Row persistedRow in candidates) {
            if(pending.Count>=Capacity)break;
            // Upgrade the durable snapshot before queueing. The caller publishes this
            // same list, so the row-state merge cannot let a stale failed/paused
            // snapshot overwrite its explicit recovery to pending.
            persistedRow.translationState="pending";persistedRow.chinese=persistedRow.original;persistedRow.translatedObjects=persistedRow.objects;persistedRow.automatic=true;
            var row=persistedRow.Clone();row.attempts=0;row.queuedUtc=nowUtc;
            var node=pending.First;while(node!=null&&node.Value.order<=row.order)node=node.Next;
            if(node==null)pending.AddLast(row);else pending.AddBefore(node,row);
            queuedIds.Add(row.id);recoveredIds.Add(row.id);added++;
        }
        RemoveReadyRows(recoveredIds);
        return added;
    }
    public void ClearQueue() {int originals=0;foreach(Row row in ready)if(row.translationState=="original")originals++;Paused+=pending.Count+originals;pending.Clear();ready.Clear();}
    public void Trim() {while(pending.Count>Capacity) {Row row=pending.Last.Value;pending.RemoveLast();Dropped++;MarkTranslationState(row,"dropped");}}
}
public sealed class LogTail {
    const int MaximumReadBytes=512*1024,MaximumLineBytes=128*1024;
    readonly byte[] block=new byte[64*1024];
    string path; long offset; string checkpoint; string pending=""; DateTime created;
    bool discardingLine;
    static string Anchor(FileStream stream,long at) {
        int count=(int)Math.Min(64,at);byte[] bytes=new byte[count];stream.Seek(at-count,SeekOrigin.Begin);
        int read=0,n;while(read<count&&(n=stream.Read(bytes,read,count-read))>0)read+=n;
        return Convert.ToBase64String(bytes,0,read);
    }
    public void Attach(string file) {
        path=file;offset=0;checkpoint=null;pending="";discardingLine=false;created=DateTime.MinValue;
        if(File.Exists(file))using(var stream=new FileStream(file,FileMode.Open,FileAccess.Read,FileShare.ReadWrite|FileShare.Delete)) {
            offset=stream.Length;checkpoint=Anchor(stream,offset);created=File.GetCreationTimeUtc(file);
        }
    }
    public List<string> Read() {
        var lines=new List<string>();if(path==null||!File.Exists(path))return lines;
        using(var stream=new FileStream(path,FileMode.Open,FileAccess.Read,FileShare.ReadWrite|FileShare.Delete)) {
            DateTime creation=File.GetCreationTimeUtc(path);
            long length=stream.Length;
            bool replaced=length<offset || (checkpoint!=null && Anchor(stream,offset)!=checkpoint) || (created!=DateTime.MinValue&&created!=creation);
            long position=replaced?0:offset;
            string fragment=replaced?"":pending;
            bool discard=!replaced&&discardingLine;
            stream.Seek(position,SeekOrigin.Begin);
            // Drain bursts from the shared log without chasing an active writer
            // indefinitely on the UI thread. Scan each block once.
            int remaining=(int)Math.Min(MaximumReadBytes,length-position);
            while(remaining>0) {
                int count=stream.Read(block,0,Math.Min(block.Length,remaining));
                if(count==0)break;
                position+=count;remaining-=count;
                string data=fragment+Encoding.ASCII.GetString(block,0,count);
                int start=0,end;
                while((end=data.IndexOf('\n',start))>=0) {
                    if(!discard&&end-start<=MaximumLineBytes)lines.Add(data.Substring(start,end-start).TrimEnd('\r'));
                    discard=false;start=end+1;
                }
                // No supported record exceeds the limit. Ignore only that line,
                // including its suffix if the newline arrives on a later tick.
                if(data.Length-start>MaximumLineBytes)discard=true;
                fragment=discard?"":data.Substring(start);
            }
            // If a read or checkpoint fails, the next tick retries the whole batch.
            checkpoint=Anchor(stream,position);
            offset=position;created=creation;pending=fragment;discardingLine=discard;
        }return lines;
    }
}
}

// Deterministic fixture checks. No game files, network, credentials, or chat logs.
namespace ChatBridgeReturn {
public static class TransportTests {
    static void Check(bool condition,string message) {if(!condition)throw new InvalidOperationException("Transport fixture: "+message);}
    static void ProviderSwitchProtocol() {
        string id=new string('a',32),wire="Info: CBRETURN|PROVIDER|fixture_revision-1|google|"+id;ProviderSwitchRequest request;
        Check(ProviderSwitchRequest.TryRead(wire,out request)&&request.RequestId==id&&request.Revision=="fixture_revision-1"&&request.Provider=="google","modern provider request lost its distinct ID/revision/target");
        Check(ProviderSwitchRequest.TryRead("CBRETURN|PROVIDER|fixture_revision-1|free\r",out request)&&request.RequestId==null&&request.Provider=="free","legacy provider request compatibility changed");
        foreach(string invalid in new[]{wire+"|extra",wire.Replace(id,new string('a',31)),wire.Replace(id,new string('A',32)),wire.Replace(id,""),wire.Replace("|google|","|unknown|"),wire.Replace("fixture_revision-1",""),wire.Replace("fixture_revision-1",new string('r',81)),wire+"\nextra"})Check(!ProviderSwitchRequest.TryRead(invalid,out request),"malformed provider request accepted");
        Console.WriteLine("PASS: independent provider request GUID/revision/target parsing, legacy compatibility and bounded malformed-envelope rejection");
    }
    static void ComposeProtocol() {
        string id=new string('a',32),prefix="Info: CBRETURN|COMPOSE|"+id+"|en|fixture1|";ComposeRequest item;
        Check(ComposeRequest.TryRead(prefix+Bridge.HexDraft("你好，队伍还有位置吗？"),out item)&&item.Id==id&&item.Language=="en"&&item.Revision=="fixture1"&&item.Input=="你好，队伍还有位置吗？","game-origin Chinese input lost data");
        Check(ComposeRequest.TryRead(prefix.Replace("|en|","|ru|")+Bridge.HexDraft("寻找 DPS 123"),out item)&&item.Language=="ru","Russian target input lost");
        foreach(string bad in new[]{"","0","GG","81","FF","00","0A","0D","09","20","2F71756974","202F71756974",Bridge.HexDraft("你好")+"0A",Bridge.HexDraft(new string('中',1501))})
            Check(!ComposeRequest.TryRead(prefix+bad,out item),"bad compose bytes accepted: "+bad.Substring(0,Math.Min(30,bad.Length)));
        foreach(string bad in new[]{prefix.Replace(id,new string('a',31)),prefix.Replace("|en|","|de|"),prefix.Replace("|en|","|EN|"),prefix.Replace("fixture1",""),prefix.Replace("fixture1","a|b")})
            Check(!ComposeRequest.TryRead(bad+"313233",out item),"malformed compose envelope accepted");
        Check(!ComposeRequest.TryRead(prefix+"313233|junk",out item),"compose trailing fields accepted");
        Check(ComposeRequest.TryRead(prefix+"313233\r",out item)&&item.Input=="123","CRLF numeric input failed");
        foreach(string bad in new[]{"你好\n","\u200b你好","你好😀"," /quit",new string('中',1501)}) {bool rejected=false;try {ComposeRequest.ValidateInput(bad);}catch(IOException) {rejected=true;}Check(rejected,"invalid authored input accepted");}
    }
    static CaptureEvent Payload(string id,int channel,string text) {
        return new CaptureEvent{Id=id,Channel=channel,Row=new Row{channel=channel,who="Fixture",original=text,automatic=true}};
    }
    static void Protocol() {
        CaptureEvent item;
        Check(CaptureProtocol.TryRead("Info: CBRETURN|CHAT2|session_1|17|-2|506C61796572|68656C6C6F",out item),"CHAT2 rejected");
        Check(item.Id=="session_1:17"&&item.Channel==-2&&item.Row.channel==-2&&item.Row.who=="Player"&&item.Row.original=="hello"&&item.Row.automatic,"CHAT2 field loss");
        Check(CaptureProtocol.TryRead("CBRETURN|SEEN2|session-2|18|987654321",out item)&&item.Row==null&&item.Channel==987654321,"unknown SEEN2 channel rejected");
        Check(CaptureProtocol.TryRead("CBRETURN|CHAT|77||6869",out item)&&item.Id==null&&item.Row.who==""&&item.Row.original=="hi","legacy CHAT broken");
        Check(CaptureProtocol.TryRead("CBRETURN|CHAT2|r|2|-10001||4142\r",out item)&&item.Channel==-10001,"synthetic event category rejected");
        foreach(string invalid in new[]{
            "CBRETURN|CHAT2|s|1|2", "CBRETURN|SEEN2|s|1|2||4142", "CBRETURN|CHAT2|s|1|2|4|4142",
            "CBRETURN|CHAT2|s|1|2||414", "CBRETURN|CHAT2|s|1|2||GG", "CBRETURN|CHAT|2||4G",
            "CBRETURN|CHAT2|s|-1|2||4142", "CBRETURN|CHAT|9999999999||4142", "CBRETURN|SEEN2||1|2",
            "CBRETURN|CHAT2|s|1|2||4142|unexpected"
        }) Check(!CaptureProtocol.TryRead(invalid,out item),"malformed transport accepted: "+invalid);
        Check(CaptureProtocol.ChannelName(8765).Contains("8765")&&CaptureProtocol.ChannelName(-2).Contains("-2"),"dynamic channel labels missing");
    }
    static void TimestampedProtocol() {
        long capturedAtMs=1796083200123L;string prefix="Info: CBRETURN|CHAT5|timestamp-1|1|-17|",suffix="||"+Bridge.Hex("hello")+"|";CaptureEvent item;
        Check(CaptureProtocol.TryRead(prefix+capturedAtMs+suffix,out item)&&item.Row.capturedAtMs==capturedAtMs&&item.Row.original=="hello"&&item.Row.objects=="","plain CHAT5 timestamp or empty object metadata lost");
        foreach(long value in new[]{0L,ChatObjects.MaximumSafeInteger})Check(CaptureProtocol.TryRead(prefix+value+suffix,out item)&&item.Row.capturedAtMs==value,"safe CHAT5 timestamp lost precision or unknown time rejected");
        foreach(string invalid in new[]{"","01","00","-1","+1","1.0","1e3"," 1","9007199254740992","99999999999999999"})Check(!CaptureProtocol.TryRead(prefix+invalid+suffix,out item),"invalid CHAT5 timestamp accepted: "+invalid);
        Check(!CaptureProtocol.TryRead((prefix+capturedAtMs+suffix).TrimEnd('|'),out item),"CHAT5 missing metadata separator accepted");
        string objectText="【物品：时间戳装备】";var span=new ChatObjectSpan{Start=0,Length=objectText.Length,Color="FF2080FF",ItemId=ChatObjects.MaximumSafeInteger,CapturedWorldMs=3000,CapturedPlayMs=1000,HasInteractionMetadata=true};string metadata=ChatObjects.Encode(objectText,new[]{span});
        Check(CaptureProtocol.TryRead(prefix+capturedAtMs+"||"+Bridge.Hex(objectText)+"|"+metadata,out item)&&item.Row.capturedAtMs==capturedAtMs&&ChatObjects.Read(item.Row.original,item.Row.objects)[0].ItemId==ChatObjects.MaximumSafeInteger,"CHAT5 item identity and event timestamp did not coexist");
        Check(!CaptureProtocol.TryRead(prefix+capturedAtMs+"||"+Bridge.Hex(objectText)+"|1,"+Bridge.GameDraftEncoding.GetByteCount(objectText)+",FF2080FF",out item),"CHAT5 accepted legacy object metadata");
        foreach(string legacy in new[]{"CBRETURN|CHAT2|old|1|77||"+Bridge.Hex("hello"),"CBRETURN|CHAT|77||"+Bridge.Hex("hello"),"CBRETURN|CHAT3|old|1|77||"+Bridge.Hex(objectText)+"|1,"+Bridge.GameDraftEncoding.GetByteCount(objectText)+",FF2080FF","CBRETURN|CHAT4|old|1|77||"+Bridge.Hex(objectText)+"|"+metadata})Check(CaptureProtocol.TryRead(legacy,out item)&&item.Row.capturedAtMs==0,"legacy capture acquired a fake receive/translation timestamp");
        string longText=new String('a',1499)+objectText+" tail "+new String('b',1501);span.Start=1499;metadata=ChatObjects.Encode(longText,new[]{span});Check(CaptureProtocol.TryRead(prefix+capturedAtMs+"||"+Bridge.Hex(longText)+"|"+metadata,out item),"timestamp split fixture rejected");
        var buffer=new ChatBuffer();buffer.Observe(item,true);int count=0;Row row;while((row=buffer.Take())!=null) {Check(row.capturedAtMs==capturedAtMs,"queue segmentation replaced event timestamp");if(count==0) {buffer.Retry(row);Check(buffer.Take().capturedAtMs==capturedAtMs,"retry replaced event timestamp");}count++;}Check(count==3,"timestamped event was truncated or not split");
        Console.WriteLine("PASS: CHAT5 plain/rich capture, canonical safe event milliseconds, no fabricated legacy times, item identity coexistence and unchanged queue/slice/retry timestamps");
    }
    static void IdentifiedAndImmediate() {
        string wire="CBRETURN|CHAT6|identified-session|17|77|1796083200123|"+Bridge.Hex("Sender")+"|"+Bridge.Hex(new String('a',1501))+"||out|"+Bridge.Hex("Receiver")+"|"+Bridge.Hex("Server")+"|"+Bridge.Hex("sender-uid")+"|"+Bridge.Hex("recipient-uid")+"|whisper";CaptureEvent capture;
        Check(CaptureProtocol.TryRead(wire,out capture)&&capture.Row.direction=="out"&&capture.Row.recipient=="Receiver"&&capture.Row.shard=="Server"&&capture.Row.senderUnique=="sender-uid"&&capture.Row.recipientUnique=="recipient-uid"&&capture.Row.kind=="whisper"&&capture.Row.sourceId=="identified-session:17"&&String.IsNullOrEmpty(capture.Row.session),"CHAT6 private identity lost or capture reload mistaken for login session");
        foreach(string malformed in new[]{wire+"|extra",wire.Replace("|out|","|sideways|"),wire.Replace("|whisper","|unknown"),wire.Replace(Bridge.Hex("Receiver"),"0A"),wire.Replace(Bridge.Hex("sender-uid"),"A")})Check(!CaptureProtocol.TryRead(malformed,out capture),"malformed CHAT6 metadata accepted");
        string withSession=wire+"|"+Bridge.Hex("game-login-1796080000000");Check(CaptureProtocol.TryRead(withSession,out capture)&&capture.Row.session=="game-login-1796080000000","CHAT6 real game session lost");
        foreach(string malformedSession in new[]{"A","0A",new String('A',514)})Check(!CaptureProtocol.TryRead(wire+"|"+malformedSession,out capture),"malformed real game session accepted");
        Check(CaptureProtocol.TryRead(withSession.Replace("identified-session|17", "next-reload|1"),out capture)&&capture.Row.session=="game-login-1796080000000"&&capture.Row.sourceId=="next-reload:1","capture reload changed real game session or reused source identity");
        Check(CaptureProtocol.TryRead(withSession,out capture),"CHAT6 source fixture changed");var buffer=new ChatBuffer();buffer.Observe(capture,true);Check(buffer.Count==2&&buffer.ReadyCount==2,"foreign originals not immediately displayed beside translation queue");
        var snapshots=buffer.ReadyRows();Row first=buffer.Take(),second=buffer.Take();
        Check(first.id!=second.id&&first.sourceId==second.sourceId&&first.order+1==second.order&&first.direction=="out"&&second.recipient=="Receiver"&&second.kind=="whisper"&&first.session=="game-login-1796080000000"&&second.session==first.session,"segmentation lost identity/direction/stable order/game session");
        Check(snapshots[0].id==first.id&&snapshots[0].chinese==first.original&&snapshots[0].translationState=="pending"&&!Object.ReferenceEquals(snapshots[0],first),"pending original aliases translator row");
        first.chinese="完成译文";first.translationState="ready";Check(snapshots[0].chinese==first.original&&snapshots[0].translationState=="pending","inflight translation mutated visible snapshot");
        var rows=Bridge.UpsertRows(new Row[0],snapshots);rows=Bridge.UpsertRows(rows,new[]{first});Check(rows.Count==2&&rows[0].id==first.id&&rows[0].chinese=="完成译文"&&rows[0].order==first.order,"translation duplicated original or moved capture order");
        rows=Bridge.UpsertRows(rows,snapshots);Check(rows.Count==2&&rows[0].chinese=="完成译文"&&rows[0].translationState=="ready","stale pending snapshot overwrote completed translation");
        buffer.MarkTranslationState(second,"failed");var failed=buffer.ReadyRows();Check(failed.Count==2&&failed[1].id==second.id&&failed[1].chinese==second.original&&failed[1].translationState=="failed","failure lost original or created new identity");
        buffer.CompleteReady(buffer.ReadyCount);long displayed=buffer.Displayed;buffer.MarkTranslationState(second,"paused");Check(buffer.ReadyRows()[0].translationState=="paused"&&buffer.ReadyRows()[0].chinese==second.original,"pause did not preserve original");buffer.CompleteReady(1);Check(buffer.Displayed==displayed,"status update counted as a new displayed message");
        var replay=new ChatBuffer();replay.Observe(capture,true);Check(replay.ReadyRows()[0].id==first.id,"same source acquired different stable row identity");
        var capped=new ChatBuffer {Capacity=1};capped.Observe(capture,true);Check(capped.Count==1&&capped.ReadyCount==2&&capped.ReadyRows()[1].translationState=="dropped"&&capped.ReadyRows()[1].chinese==second.original,"overflow discarded readable original");
        Console.WriteLine("PASS: CHAT6 private identity, stable source/part IDs, immediate isolated originals, upsert completion without new unread identity, failure/overflow originals and stale snapshot precedence");
    }
    static void NativeStyleProtocol() {
        Func<string,string,string> envelope=delegate(string messageText,string objectMetadata) {return "CBRETURN|CHAT6|style-session|3|77|1796083200123||"+Bridge.Hex(messageText)+"|"+objectMetadata+"|in|||||player";};
        string old=envelope("legacy style fixture","");CaptureEvent capture;
        Check(CaptureProtocol.TryRead(old,out capture)&&capture.Row.nativeStyle==null&&capture.Row.nativeClass==null,"legacy CHAT6 acquired a native style/class");
        Check(CaptureProtocol.TryRead(old+"|"+Bridge.Hex("fixture-game"),out capture)&&capture.Row.nativeStyle==null&&capture.Row.nativeClass==null&&capture.Row.session=="fixture-game","session-only CHAT6 acquired a native style/class");
        foreach(string key in new[]{"system_money_avatar","future_native_color",new String('a',80)}) {
            Check(CaptureProtocol.TryRead(old+"||"+key,out capture)&&capture.Row.nativeStyle==key&&capture.Row.session==""&&capture.Row.channel==77,"valid native key or empty game-session boundary lost");
            Check(CaptureProtocol.TryRead(old+"|"+Bridge.Hex("fixture-game")+"|"+key,out capture)&&capture.Row.nativeStyle==key&&capture.Row.session=="fixture-game","native key changed game-session identity");
            Check(capture.Row.Clone().nativeStyle==key,"row clone lost native color classification");
        }
        foreach(string bad in new[]{"","LogColorYellow","system.notice","system notice","<span>","system_notice|extra",new String('a',81)})Check(!CaptureProtocol.TryRead(old+"||"+bad,out capture),"invalid native style key accepted");
        Check(!CaptureProtocol.TryRead(old+"|system_notice",out capture),"native style accepted without its game-session field");
        foreach(string nativeClass in new[]{"LogColorBlack","LogColorBlue","LogColorBrown","LogColorCian","LogColorCyan","LogColorGold","LogColorGreen","LogColorLightGreen","LogColorLightRed","LogColorMagenta","LogColorOrange","LogColorPink","LogColorRed","LogColorSlateBlue","LogColorViolet","LogColorWhite","LogColorYellow"}) {
            string explicitWire=old.Replace("|77|","|-10101|").Replace("|player","|system")+"|"+Bridge.Hex("fixture-game")+"|system_progress_experience|"+nativeClass;
            Check(CaptureProtocol.TryRead(explicitWire,out capture)&&capture.Row.nativeClass==nativeClass&&capture.Row.nativeStyle=="system_progress_experience"&&capture.Row.session=="fixture-game"&&capture.Row.channel==-10101,"explicit native class replaced its filter/session or was lost");
            Check(capture.Row.Clone().nativeClass==nativeClass,"row clone lost explicit native class");
            Check(CaptureProtocol.TryRead(old+"|||"+nativeClass,out capture)&&capture.Row.nativeStyle==null&&capture.Row.nativeClass==nativeClass,"explicit class without a filter lost its empty field boundary");
        }
        foreach(string bad in new[]{"","LogColorUnknown","logcolorlightred","system_warning","LogColorLightRed|extra","<span>",new String('a',81)})Check(!CaptureProtocol.TryRead(old+"||system_progress_experience|"+bad,out capture),"invalid explicit native class accepted");
        string itemText="【物品：样式测试装备】",body=new String('a',1499)+itemText+" tail";
        var span=new ChatObjectSpan{Start=1499,Length=itemText.Length,Color="FF2080FF",ItemId=123456,CapturedWorldMs=3000,CapturedPlayMs=1000,HasInteractionMetadata=true};
        Check(CaptureProtocol.TryRead(envelope(body,ChatObjects.Encode(body,new[]{span}))+"||future_native_color|LogColorLightRed",out capture),"native filter/class and object metadata did not coexist");
        var buffer=new ChatBuffer();buffer.Observe(capture,true);var snapshots=buffer.ReadyRows();Row first=buffer.Take(),second=buffer.Take();
        Check(first!=null&&second!=null&&buffer.Take()==null&&first.nativeStyle=="future_native_color"&&second.nativeStyle==first.nativeStyle&&snapshots[0].nativeStyle==first.nativeStyle&&snapshots[1].nativeStyle==first.nativeStyle,"split queue or original snapshot lost native style");
        Check(first.nativeClass=="LogColorLightRed"&&second.nativeClass==first.nativeClass&&snapshots[0].nativeClass==first.nativeClass&&snapshots[1].nativeClass==first.nativeClass,"split queue or original snapshot lost explicit native class");
        var objects=ChatObjects.Read(second.original,second.objects);Check(objects.Count==1&&objects[0].ItemId==123456&&objects[0].Color=="FF2080FF"&&second.channel==77,"native style altered item quality, identity or channel");
        Console.WriteLine("PASS: optional CHAT6 native filter and allowlisted explicit-class metadata, old/session-only/class-only compatibility, bounded validation and unchanged split/item/snapshot/channel metadata");
    }
    static void AllPlayerChannels() {
        var buffer=new ChatBuffer();
        buffer.Observe(Payload("channel:one",3021,"party message"),true);
        buffer.Observe(Payload("channel:two",3027,"raid message"),true);
        buffer.Observe(Payload("channel:three",-7654321,"unknown channel"),true);
        Check(buffer.Count==3&&buffer.ContentFiltered==0&&buffer.Filtered==0,"player channels were not all queued");
        Check(buffer.Take().channel==3021&&buffer.Take().channel==3027&&buffer.Take().channel==-7654321,"channel attribution/order changed in the all-channel queue");
        Row retry=new Row{channel=-7654321,original="retry"};buffer.Retry(retry);
        Check(buffer.Take()==retry,"an unknown player channel was excluded from retries");
        var npc=new ChatBuffer();npc.Observe(Payload("channel:npc",-10003,"legacy npc row"),true);Check(npc.Channels.ContainsKey(-10003)&&npc.Count==0&&npc.ReadyCount==1&&npc.Filtered==0,"NPC originals were dropped or entered translation");
        var bounded=new ChatBuffer();for(int i=0;i<100;i++)bounded.Observe(Payload("many:"+i,i,"hello"),true);
        Check(bounded.Channels.Count==64&&bounded.Count==100,"channel observation bounds incorrectly suppressed undiscovered player channels");
        Console.WriteLine("PASS: every known/unknown signed player channel, channel attribution/order, retry eligibility, bounded observations and separately displayed NPC originals");
    }
    static void Buffer() {
        var buffer=new ChatBuffer{Capacity=5000};
        Check(buffer.Observe(Payload("s:1",-2,"hello"),true),"first event rejected");
        Check(!buffer.Observe(Payload("s:1",-2,"hello"),true),"event-id replay accepted");
        Check(buffer.Observe(Payload("s:2",-2,"hello"),true),"normal repeated text rejected");
        Check(buffer.Observe(Payload("s:3",77,"hello"),true),"cross-channel repeated text rejected");
        Check(buffer.Received==3&&buffer.Payloads==3&&buffer.Count==3&&buffer.Channels[-2]==2&&buffer.Channels[77]==1,"capture statistics incorrect");
        var ordered=new ChatBuffer {OrderSequence=8};ordered.Observe(Payload("ordered:1",77,"A remote sentence"),true);ordered.Observe(Payload("ordered:2",77,"DPS"),true);
        Row localFirst=ordered.TakeMatching(delegate(Row candidate) {return candidate.original=="DPS";});Row remoteLater=ordered.Take();
        Check(localFirst.order==10&&remoteLater.order==9,"Local glossary bypass lost original capture order");ordered.Retry(remoteLater);Check(ordered.Take().order==9,"Retry changed original capture order");
        var repeated=new ChatBuffer();
        Check(repeated.Observe(Payload(null,5,"repeat"),true)&&repeated.Observe(Payload(null,5,"repeat"),true)&&repeated.Count==2,"legacy same-text repetition lost");
        var many=new ChatBuffer{Capacity=4000};
        for(int i=0;i<3000;i++)Check(many.Observe(Payload("long:"+i,i%3-2,"same body"),true),"capture stopped before 3000");
        Check(many.Received==3000&&many.Count==3000&&many.Dropped==0,"2000-message ceiling returned");
        Check(!many.Observe(Payload("long:2999",0,"same body"),true),"recent id dedupe expired early");
        Check(many.Observe(Payload("long:0",-2,"same body"),true)&&many.Received==3001,"bounded event-id cache never evicts");
        var overflow=new ChatBuffer{Capacity=2};
        for(int i=0;i<4;i++)overflow.Observe(Payload("q:"+i,6,"hello"),true);
        Check(overflow.Count==2&&overflow.Received==4&&overflow.Dropped==2,"overflow is invisible or unbounded");
        overflow.Capacity=1;overflow.Trim();Check(overflow.Count==1&&overflow.Dropped==3,"capacity reduction not counted");
        overflow.ClearQueue();Check(overflow.Count==0&&overflow.Paused==1,"clear/pause discarded rows silently");
        var filtered=new ChatBuffer();
        filtered.Observe(Payload("f:1",-2,"private"),true);
        filtered.Observe(Payload("f:2",77,"visible"),true);
        Check(filtered.Received==2&&filtered.Filtered==0&&filtered.Count==2&&filtered.Channels[-2]==1,"all-channel reception totals incorrect");
        Check(filtered.Take().channel==-2&&filtered.Take().channel==77,"player channel did not reach the translation queue");
        filtered.Observe(Payload("f:3",88,"  "),true);Check(filtered.Filtered==1,"blank input entered queue");
        var paused=new ChatBuffer();paused.Observe(Payload("p:1",5,"off"),false);
        paused.Observe(new CaptureEvent{Id="p:2",Channel=-2,Row=null},true);
        Check(paused.Received==2&&paused.Paused==2&&paused.Count==0&&paused.Payloads==0&&paused.Channels[-2]==1,"paused/SEEN2 statistics wrong");
    }
    static void SegmentsAndRetries() {
        string input=new String('A',1499)+Char.ConvertFromUtf32(0x1F642)+new String('B',2000);
        var buffer=new ChatBuffer();buffer.Observe(Payload("split:1",77,input),true);
        var joined=new StringBuilder();int parts=0;Row row;
        while((row=buffer.Take())!=null) {
            Check(row.original.Length>0&&row.original.Length<=1500,"segment size out of bounds");
            Check(!Char.IsLowSurrogate(row.original[0])&&!Char.IsHighSurrogate(row.original[row.original.Length-1]),"UTF16 surrogate pair split");
            Check(row.channel==77&&row.who=="Fixture"&&row.automatic,"segmentation lost metadata");joined.Append(row.original);parts++;
        }
        Check(joined.ToString()==input&&parts==3,"long text truncated, duplicated or reordered");
        buffer.Observe(Payload("retry:1",2,"retry me"),true);row=buffer.Take();
        buffer.Retry(row);Check(buffer.Count==1&&buffer.Retries==1&&row.attempts==1,"first retry lost");
        row=buffer.Take();buffer.Retry(row);Check(buffer.Count==1&&buffer.Retries==2&&row.attempts==2,"second retry lost");
        row=buffer.Take();buffer.Retry(row);Check(buffer.Count==0&&buffer.Failed==1&&buffer.Retries==2,"retry cap not enforced");
        var full=new ChatBuffer{Capacity=1};full.Observe(Payload("full:1",2,"queued"),true);full.Retry(new Row{original="retry"});
        Check(full.Count==1&&full.Dropped==1&&full.Failed==1,"retry overflow invisible");
    }
    static void RecoverPersistedRows() {
        const string objectText="【物品：恢复测试装备】";var span=new ChatObjectSpan{Start=6,Length=objectText.Length,Color="FF2080FF",ItemId=314159,CapturedWorldMs=1796083200123L,CapturedPlayMs=1796083199000L,HasInteractionMetadata=true};
        string original="Hello "+objectText+" x3",objectMetadata=ChatObjects.Encode(original,new[]{span});
        var persisted=new List<Row>{
            new Row{id="recover-failed",order=10,channel=77,who="Sender",original=original,chinese=original,objects=objectMetadata,translatedObjects=objectMetadata,translationState="failed",sourceId="recover-source",session="recover-session",capturedAtMs=1796083200123L},
            new Row{id="recover-paused",order=20,channel=-2,who="Sender",original="Please wait for recovery.",chinese="Please wait for recovery.",translationState="paused"},
            new Row{id="recover-drop",order=30,channel=3021,who="Sender",original="A dropped party message.",chinese="A dropped party message.",translationState="dropped"},
            new Row{id="recover-ready",order=40,channel=77,who="Sender",original="Already translated.",chinese="已完成。",translationState="ready"},
            new Row{id="recover-local",order=50,channel=77,who="Sender",original="队伍已经集结。",chinese="队伍已经集结。",translationState="failed"},
            new Row{id="recover-pending",order=60,channel=77,who="Sender",original="Not a persisted retry state.",chinese="Not a persisted retry state.",translationState="pending"}
        };
        var buffer=new ChatBuffer{Capacity=2};DateTime now=new DateTime(2026,12,6,12,0,0,DateTimeKind.Utc);
        var staleDisplay=new ChatBuffer{Capacity=1};staleDisplay.MarkTranslationState(persisted[0].Clone(),"failed");
        Check(staleDisplay.ReadyCount==1&&staleDisplay.RecoverPersistedRows(new List<Row>{persisted[0].Clone()},delegate(Row row) {return true;},now)==1&&staleDisplay.ReadyCount==0,"recovery left a stale terminal display snapshot that could overwrite pending state");
        int added=buffer.RecoverPersistedRows(persisted,delegate(Row row) {return true;},now);
        Check(added==2&&buffer.Count==2,"bounded persisted recovery did not fill exactly the available slots");
        Check(persisted[0].translationState=="pending"&&persisted[1].translationState=="pending"&&persisted[2].translationState=="dropped"&&persisted[3].translationState=="ready"&&persisted[4].translationState=="failed"&&persisted[5].translationState=="pending","recovery changed excluded/terminal states or failed to publish pending state");
        Row first=buffer.Take(),second=buffer.Take();Check(first.id=="recover-failed"&&second.id=="recover-paused"&&first.order==10&&second.order==20,"recovery changed stable message identity/order or queued outside capture order");
        var restoredObjects=ChatObjects.Read(first.original,first.objects);Check(first.objects==objectMetadata&&first.chinese==first.original&&first.translatedObjects==first.objects&&first.sourceId=="recover-source"&&first.session=="recover-session"&&first.capturedAtMs==1796083200123L&&restoredObjects.Count==1&&restoredObjects[0].ItemId==314159&&restoredObjects[0].Color=="FF2080FF"&&restoredObjects[0].CapturedWorldMs==span.CapturedWorldMs,"recovery changed stable ID payload, order metadata, or item-link metadata");
        Check(buffer.RecoverPersistedRows(persisted,delegate(Row row) {return true;},now)==1&&buffer.Count==1&&persisted[2].translationState=="pending","recovery did not refill one newly available slot from the persisted drop state");
        Check(buffer.RecoverPersistedRows(persisted,delegate(Row row) {return true;},now)==0&&buffer.Count==1,"repeated recovery queued the same message twice");
        Row third=buffer.Take();Check(third.id=="recover-drop"&&third.order==30&&buffer.Take()==null,"bounded refill reordered or duplicated recovered history");
        Console.WriteLine("PASS: bounded persisted failed/paused/drop requeue, ordered stable IDs, exact rich-item metadata, excluded ready/local/pending rows and duplicate-safe refill");
    }
    static void Languages() {
        foreach(string local in new[]{"纯中文消息。","123 ×3","https://example.com/path?lang=en","www.example.com/hello","<header name='English'>123</header>","こんにちは","안녕하세요","γειά σου","مرحبا","Привіт друзі","hello і","café français","cafe\u0301","Hello こんにちは","Привет Україна","勇士 こんにちは"}) {
            Check(TranslationLanguage.IncomingSource(local)==null,"unsupported script/data entered incoming provider: "+local);
            var direct=new ChatBuffer();direct.Observe(Payload("local:1",77,local),true);
            Check(direct.Count==0&&direct.ReadyCount==1&&direct.ReadyRows()[0].original==local&&direct.ReadyRows()[0].chinese==local&&direct.Retries==0,"local-only original lost or queued");
        }
        foreach(string supported in new[]{"Hello, where is the group?","Привет, герой!","Ёлка и ёж","李明 hello friend","张三 tank heal pls","Привет, hello!","hi https://example.com"})
            Check(TranslationLanguage.IncomingSource(supported)==(supported.Contains("Привет")||supported.Contains("Ёлка")?"ru":"en"),"English/Russian candidate blocked");
        foreach(string chinese in new[]{"你好，勇士。请前往城堡。","繁體中文也不用翻譯。","你好 John Smith，背包有 [Sword of Light] x3。","HP 100，DPS 200，NPC 等级 20。","欢迎来到 Allods Online。","打开 https://example.com/path 查看帮助","获得【Sword of Light】。","<header name='foreign attribute'>中文正文</header>","我在 LFG 频道等队伍，DPS 已经够了。","队伍还缺一个 DPS，LFM 只是缩写。","说明里的 HP DPS NPC LFG WTS 都不用翻译。","中文说明：lfg lfm wts wtb wtt。","你好 John Smith，获得【Astral Mount】。","<header name='LFM astral'>中文正文</header>"})
            Check(TranslationLanguage.ShouldSkipChinese(chinese),"Chinese text/name/item unnecessarily translated: "+chinese);
        foreach(string foreign in new[]{"Привет, герой!","Hello, where is the castle?","李明: Привет, where is the group?","你好，please help me find the portal.","李明 hello friend","Привет [中文物品]","勇士 こんにちは","勇士 안녕하세요","你好，Where is it?","李明 LFM astral","李明 WTS mount","张三 tank heal pls","张三 TANK HEAL PLS","队员 WTB gear","李明 lfg heroic","李明 pls invite"})
            Check(!TranslationLanguage.ShouldSkipChinese(foreign),"foreign/mixed speech was suppressed: "+foreign);
        foreach(string objectOnly in new[]{"【物品：印戒 战争遗产】","[印戒 战争遗产]","【物品：印戒 战争遗产】 【物品：第二件装备】","123 【物品：印戒 战争遗产】","出售【物品：印戒 战争遗产】","你好，获得【物品：Sword of Light】。"})
            Check(TranslationLanguage.ShouldSkipChinese(objectOnly),"Chinese/object-only content unnecessarily translated: "+objectOnly);
        foreach(string itemSpeech in new[]{"hi guys 【物品：印戒 战争遗产】","guys [印戒 战争遗产]","hi 【物品：印戒 战争遗产】","DPS 【物品：印戒 战争遗产】","gg 【成就：中文成就】","【物品：印戒 战争遗产】 nice","hi 【物品：印戒 战争遗产】 guys 【物品：第二件装备】","Привет 【物品：印戒 战争遗产】"})
            Check(!TranslationLanguage.ShouldSkipChinese(itemSpeech),"Short foreign speech with a linked object was suppressed: "+itemSpeech);
        var equipment=new ChatBuffer();equipment.Observe(Payload("lang:item",77,"hi guys 【物品：印戒 战争遗产】"),true);
        Check(equipment.Count==1&&equipment.ChineseSkipped==0&&equipment.Take().original=="hi guys 【物品：印戒 战争遗产】","Equipment speech was lost before translation");
        var buffer=new ChatBuffer();buffer.Observe(Payload("lang:1",77,"玩家已经在说中文。"),true);buffer.Observe(Payload("lang:2",-10003,"Привет, герой!"),true);buffer.Observe(Payload("lang:3",-10004,"Story dialogue"),true);
        Check(buffer.Received==3&&buffer.ChineseSkipped==1&&buffer.Filtered==0&&buffer.ContentFiltered==0&&buffer.Count==0&&buffer.ReadyCount==3,"Chinese player chat or NPC original was discarded or sent to translation");
        Check(CaptureProtocol.ChannelName(-10003)=="NPC 说话"&&CaptureProtocol.ChannelName(-10004)=="NPC 剧情"&&CaptureProtocol.ChannelName(-10005)=="NPC 私聊"&&CaptureProtocol.ChannelName(-10006)=="NPC 呼喊","NPC categories no longer recognizable");
        buffer.Observe(Payload("player:1",77,"Hello player"),true);buffer.Observe(Payload("player:2",-98765,"Unknown negative player channel"),true);
        Check(buffer.Count==2&&buffer.Take().channel==77&&buffer.Take().channel==-98765,"Player scope guessed a channel whitelist");
        buffer.Observe(Payload("player:mixed",-2,"李明 LFM astral"),true);
        Check(buffer.Count==1&&buffer.Take().original=="李明 LFM astral","Mixed-language player slang was dropped or changed in the queue");
        buffer.Observe(Payload("player:chinese-acronyms",98765,"说明里的 HP DPS NPC LFG WTS 都不用翻译。"),true);
        Check(buffer.Count==0&&buffer.ChineseSkipped==2,"Chinese acronym explanation entered the online queue");
        long retries=buffer.Retries,failed=buffer.Failed;
        buffer.Retry(new Row {channel=-10003,original="Legacy NPC retry"});Check(buffer.Take()==null&&buffer.ReadyCount==8,"NPC retry entered translation or lost its original");
        buffer.Retry(new Row {channel=-10004,original="DPS"});Check(buffer.TakeMatching(delegate(Row row) {return true;})==null&&buffer.ReadyCount==9&&buffer.Retries==retries&&buffer.Failed==failed,"NPC original changed translation retry/failure counters");
    }
    static void OriginalDisplay() {
        var buffer=new ChatBuffer();long time=1796083200123L;
        buffer.Observe(Payload("display:remote",77,"Please translate this player sentence"),true);
        foreach(int channel in new[]{-10002,-10003,-10004,-10005,-10006,-10100,-10102,-10113,-10200,-10201,-10199,-10299}) {
            var item=Payload("display:"+channel,channel,"English system or NPC original");item.Row.capturedAtMs=time++;
            buffer.Observe(item,true);
        }
        buffer.Observe(Payload("display:chinese",77,"中文聊天原样保留。"),true);
        Check(buffer.Count==1&&buffer.ReadyCount==14&&buffer.ChineseSkipped==1&&buffer.Retries==0&&buffer.Failed==0&&buffer.Translated==0,"original-only categories occupied translation work/counters");
        var originals=buffer.ReadyRows();long previous=0;
        foreach(var row in originals) {Check(row.original==row.chinese&&row.order>previous&&row.automatic,"original display changed text or capture ordering");previous=row.order;}
        Check(originals[1].capturedAtMs==1796083200123L&&originals[12].capturedAtMs==1796083200134L,"original display changed event time");
        Check(buffer.ReadyRows().Count==14&&buffer.ReadyCount==14,"unacknowledged display batch was consumed before publication");
        buffer.CompleteReady(5);Check(buffer.ReadyCount==9&&buffer.Displayed==5&&buffer.ReadyRows()[0]==originals[5],"display acknowledgement removed wrong records");
        string itemText="【物品：保留装备】";var span=new ChatObjectSpan{Start=0,Length=itemText.Length,Color="FF00E526",ItemId=12345,CapturedWorldMs=5000,CapturedPlayMs=1000,HasInteractionMetadata=true};
        string metadata=ChatObjects.Encode(itemText,new[]{span});var linked=Payload("display:item",-10102,itemText);linked.Row.objects=metadata;
        buffer.Observe(linked,true);var last=buffer.ReadyRows()[buffer.ReadyCount-1];
        Check(last.objects==metadata&&last.translatedObjects==metadata&&ChatObjects.Read(last.chinese,last.translatedObjects)[0].ItemId==12345,"original pass-through lost equipment identity");
        int ready=buffer.ReadyCount;buffer.Observe(Payload("display:paused",-10100,"PRIVATE PAUSED ORIGINAL"),false);
        Check(buffer.ReadyCount==ready&&buffer.Count==1&&buffer.Paused==1,"paused original entered a display or translation queue");
        buffer.ClearQueue();Check(buffer.ReadyCount==0&&buffer.Count==0&&buffer.Paused==ready+2,"pause did not clear both bounded queues");
        var bounded=new ChatBuffer();for(int i=0;i<250;i++)bounded.Observe(Payload("display:many"+i,-10101,"system "+i),true);
        Check(bounded.ReadyCount==200&&bounded.Dropped==50&&bounded.Count==0&&bounded.ReadyRows()[0].original=="system 50","original display queue is unbounded or discards its newest records");
        Check(!CaptureProtocol.IsDisplayOnlyChannel(-10001)&&!CaptureProtocol.IsDisplayOnlyChannel(-10300)&&!CaptureProtocol.IsDisplayOnlyChannel(98765),"unknown player channels were guessed as system categories");
        Console.WriteLine("PASS: NPC/system/combat and Chinese originals bypass translation, stable order/time/item identity, atomic acknowledgement, paused privacy and bounded original queue");
    }
    static void Tail() {
        string directory=Path.Combine(Path.GetTempPath(),"cb-transport-"+Guid.NewGuid().ToString("N"));Directory.CreateDirectory(directory);
        try {
            string file=Path.Combine(directory,"mods.txt");File.WriteAllText(file,new String('x',80)+"\n",Encoding.ASCII);
            var tail=new LogTail();tail.Attach(file);Check(tail.Read().Count==0,"historical chat read on attach");
            File.AppendAllText(file,"part",Encoding.ASCII);Check(tail.Read().Count==0,"half-line emitted");
            File.AppendAllText(file,"ial\r\nnext\n",Encoding.ASCII);var lines=tail.Read();
            Check(lines.Count==2&&lines[0]=="partial"&&lines[1]=="next","partial/CRLF lines damaged");
            Check(tail.Read().Count==0,"lines read twice");
            // A second of other addons' diagnostics can exceed 200 KiB.
            string heartbeat="CBRETURN|HEARTBEAT|current|1|1797984070493";
            var burst=new StringBuilder();
            for(int i=0;i<535;i++)burst.Append('x',419).Append("\r\n");
            File.AppendAllText(file,burst.Append(heartbeat).Append("\npartial").ToString(),Encoding.ASCII);
            lines=tail.Read();
            Check(lines.Count==536&&lines[535]==heartbeat,"A one-second log burst delayed a current heartbeat");
            File.AppendAllText(file,"-end\r\n",Encoding.ASCII);
            lines=tail.Read();Check(lines.Count==1&&lines[0]=="partial-end","Burst read lost or repeated a partial line");
            // Force the receipt to straddle the per-tick budget, then append
            // another line while the first batch is still being consumed.
            var backlog=new StringBuilder();
            for(int i=0;i<512;i++)backlog.Append('x',1023).Append('\n');
            backlog.Length-=8;backlog.Append('\n').Append(heartbeat).Append('\n');
            File.AppendAllText(file,backlog.ToString(),Encoding.ASCII);
            lines=tail.Read();Check(lines.Count==512&&lines[511].Length==1016,"Log read crossed its per-tick budget or lost a complete line");
            File.AppendAllText(file,"appended\n",Encoding.ASCII);
            lines=tail.Read();Check(lines.Count==2&&lines[0]==heartbeat&&lines[1]=="appended"&&tail.Read().Count==0,"Receipt split across ticks was not delivered exactly once");
            File.AppendAllText(file,heartbeat+"\n"+new String('x',150000),Encoding.ASCII);
            lines=tail.Read();Check(lines.Count==1&&lines[0]==heartbeat,"Oversized pending line lost an earlier heartbeat");
            File.AppendAllText(file,"ignored suffix\n"+heartbeat+"\n",Encoding.ASCII);
            lines=tail.Read();Check(lines.Count==1&&lines[0]==heartbeat,"Oversized line leaked its suffix or blocked recovery");
            File.AppendAllText(file,new string('z',150000),Encoding.ASCII);Check(tail.Read().Count==0,"oversized fragment emitted");
            File.WriteAllText(file,"rotated\n",Encoding.ASCII);lines=tail.Read();Check(lines.Count==1&&lines[0]=="rotated","Log rotation retained discard state from a prior file");
            File.AppendAllText(file,"stale-half",Encoding.ASCII);Check(tail.Read().Count==0,"pending fragment emitted");
            File.WriteAllText(file,"new\n",Encoding.ASCII);lines=tail.Read();Check(lines.Count==1&&lines[0]=="new","truncation lost message or kept stale half-line");
            string replacement=Path.Combine(directory,"replacement.txt");File.WriteAllText(replacement,"two\n",Encoding.ASCII);File.Delete(file);File.Move(replacement,file);
            lines=tail.Read();Check(lines.Count==1&&lines[0]=="two","same-name same-length short-log replacement missed");
            File.WriteAllText(file,new String('a',80)+"\n",Encoding.ASCII);tail.Attach(file);tail.Read();
            File.WriteAllText(replacement,new String('b',80)+"\nnew-entry\n",Encoding.ASCII);File.Delete(file);File.Move(replacement,file);
            lines=tail.Read();Check(lines.Count==2&&lines[0]==new String('b',80)&&lines[1]=="new-entry","same-name larger replacement missed");
            File.WriteAllText(file,new String('c',80)+"\nold-entry\n",Encoding.ASCII);tail.Attach(file);tail.Read();
            File.WriteAllText(replacement,new String('c',80)+"\nnew-entry\n",Encoding.ASCII);File.Delete(file);File.Move(replacement,file);
            lines=tail.Read();Check(lines.Count==2&&lines[1]=="new-entry","same-prefix same-length replacement missed");
            string missing=Path.Combine(directory,"missing.txt");var created=new LogTail();created.Attach(missing);Check(created.Read().Count==0,"missing log failed");
            File.WriteAllText(missing,"created\n",Encoding.ASCII);lines=created.Read();Check(lines.Count==1&&lines[0]=="created","newly created log missed");
        } finally {Directory.Delete(directory,true);}
    }
    public static void Run() {
        Protocol();TimestampedProtocol();IdentifiedAndImmediate();NativeStyleProtocol();AllPlayerChannels();ProviderSwitchProtocol();ComposeProtocol();Buffer();SegmentsAndRetries();RecoverPersistedRows();Languages();OriginalDisplay();Tail();
        Console.WriteLine("PASS: protocol current/legacy, negative/unknown channels, malformed hex, event id dedupe, repeated text, 3000-message continuity, Chinese original display/mixed-language, player translation scope and original-only categories, overflow/filter/pause counters, lossless UTF16 segmentation, retry limit, partial/truncated/replaced log files");
    }
}
}
