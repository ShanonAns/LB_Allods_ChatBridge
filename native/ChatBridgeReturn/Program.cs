using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Drawing;
using System.Globalization;
using System.IO;
using System.Net;
using System.Text;
using System.Text.RegularExpressions;
using System.Threading.Tasks;
using System.Web.Script.Serialization;
using System.Windows.Forms;

namespace ChatBridgeReturn {
public sealed class Row {
    public string id,who,original,chinese,objects,translatedObjects;
    public string direction,recipient,shard,senderUnique,recipientUnique,kind,translationState,sourceId,session,nativeStyle,nativeClass;
    public long order,capturedAtMs;public int channel=-1,attempts;public bool automatic;public DateTime queuedUtc;
    public Row Clone() {return (Row)MemberwiseClone();}
    Row encodedFields;string encodedLine;
    internal bool TryEncoded(out string line) {
        Row p=encodedFields;line=encodedLine;
        // Only persisted fields participate. A mutable row (or its cloned update)
        // must pass the same byte/metadata validation again if any field changes.
        return p!=null&&p.id==id&&p.who==who&&p.original==original&&p.chinese==chinese&&p.objects==objects&&p.translatedObjects==translatedObjects&&p.order==order&&p.capturedAtMs==capturedAtMs&&p.channel==channel&&p.direction==direction&&p.recipient==recipient&&p.shard==shard&&p.senderUnique==senderUnique&&p.recipientUnique==recipientUnique&&p.kind==kind&&p.translationState==translationState&&p.sourceId==sourceId&&p.session==session&&p.nativeStyle==nativeStyle&&p.nativeClass==nativeClass;
    }
    internal void CacheEncoded(string line) {Row fields=Clone();fields.encodedFields=null;fields.encodedLine=null;encodedFields=fields;encodedLine=line;}
}
public sealed class ReaderOptions {
    public int historyLimit=80;
    public bool social,progress,partyLoot;
}
public sealed class GameDraft {
    public readonly string Id,Text,Gbk,Language,ComposeRequestId;
    public const int LifetimeSeconds=90;
    public readonly DateTime CreatedUtc,ExpiresUtc;
    readonly Stopwatch lifetime=Stopwatch.StartNew();long expiresGameMs;
    public GameDraft(string text):this(text,"ru") {}
    public GameDraft(string text,string language):this(text,language,null) {}
    public GameDraft(string text,string language,string composeRequestId) {
        if(composeRequestId!=null&&!Regex.IsMatch(composeRequestId,@"\A[a-f0-9]{32}\z"))throw new IOException("中文发言标识无效。");
        ComposeRequestId=composeRequestId;Language=TranslationServices.NormalizeGameLanguage(language);
        Text=TranslationServices.ValidateGameDraft(text,Language);Gbk=Bridge.HexDraft(Text);
        Id=Guid.NewGuid().ToString("N");CreatedUtc=DateTime.UtcNow;ExpiresUtc=CreatedUtc.AddSeconds(LifetimeSeconds);
    }
    internal bool CanPublish(ComposeStatus compose) {return ComposeRequestId==null||compose!=null&&compose.Id==ComposeRequestId&&compose.State=="ready"&&compose.DraftRevision==Id&&compose.Language==Language;}
    internal long RemainingMs(DateTime utc) {return Math.Max(0,Math.Min(Bridge.UnixMilliseconds(ExpiresUtc)-Bridge.UnixMilliseconds(utc),LifetimeSeconds*1000L-lifetime.ElapsedMilliseconds));}
    internal long GameDeadline(bool clockConfirmed,long gameNow,long remaining) {
        // Bind once per draft, including when the first calibrated heartbeat arrives late.
        // Re-reading or republishing the same ID never starts a new lease.
        if(expiresGameMs==0&&clockConfirmed&&remaining>0&&gameNow>0&&gameNow<=ChatObjects.MaximumSafeInteger-remaining)expiresGameMs=gameNow+remaining;
        return expiresGameMs;
    }
}
public static class Bridge {
    public const string Folder = "LB_Allods_ChatBridge";
    public const string LegacyFolder = "ChatBridgeReturn";
    public const string FeedFolder = "LB_Allods_ChatBridgeFeed";
    public const int MaximumHistoryRows=80;
    public const int MaximumRoutineHistoryRows=16,MaximumCombatHistoryRows=8;
    const int MaximumInitialBytes=200000;
    static readonly string PublicationSession=Guid.NewGuid().ToString("N");static long publicationSequence;
    const string Descriptor="AddonDesc.(UIAddon).xdb",ArchivedDescriptor="AddonDesc.(UIAddon).xdb.LB-disabled";
    public sealed class InstallRecord { public string backup,legacy; public bool feed; }
    public static readonly Encoding GameEncoding = Encoding.GetEncoding(936);
    // Match the established CP936 Lua string/ToWString bridge. GBK contains
    // Cyrillic too; reject unrepresentable characters instead of guessing.
    public static readonly Encoding GameDraftEncoding = Encoding.GetEncoding(936,EncoderFallback.ExceptionFallback,DecoderFallback.ExceptionFallback);
    public static string Template { get { return Path.Combine(AppDomain.CurrentDomain.BaseDirectory, "Addon"); } }
    public static string Addon(string root) { return Path.Combine(root, "data", "Mods", "Addons", Folder); }
    public static string FeedAddon(string root) { return Path.Combine(root, "data", "Mods", "Addons", FeedFolder); }
    public static void Plain(string path) {
        for (var d = new DirectoryInfo(path); d != null; d = d.Parent)
            if (d.Exists && (d.Attributes & FileAttributes.ReparsePoint) != 0)
                throw new IOException("不处理链接目录，请选择真实游戏目录。");
    }
    public static string Root(string path) {
        path=Path.GetFullPath(path).TrimEnd(Path.DirectorySeparatorChar); Plain(path);
        if (!File.Exists(Path.Combine(path, "bin", "AOgame.exe")) ||
            !Directory.Exists(Path.Combine(path, "data")))
            throw new IOException("请选择同时含 bin 和 data 的游戏根目录。");
        return path;
    }
    public static void Atomic(string path, string content) {
        Plain(Path.GetDirectoryName(path));
        if (File.Exists(path) && (File.GetAttributes(path) & FileAttributes.ReparsePoint) != 0) throw new IOException("数据文件不能是链接。");
        WriteAtomicFile(path,new UTF8Encoding(false).GetBytes(content??""));
    }
    public static void AtomicBytes(string path,byte[] content) {
        Plain(Path.GetDirectoryName(path));
        if(File.Exists(path)&&(File.GetAttributes(path)&FileAttributes.ReparsePoint)!=0)throw new IOException("插件文件不能是链接。");
        WriteAtomicFile(path,content);
    }
    static void WriteAtomicFile(string path,byte[] bytes) {
        string temp=path+"."+Guid.NewGuid().ToString("N")+".new";bool owned=false;
        try {
            using(var stream=new FileStream(temp,FileMode.CreateNew,FileAccess.Write,FileShare.None)) {owned=true;stream.Write(bytes,0,bytes.Length);}
            if(File.Exists(path))File.Replace(temp,path,path+".previous");else File.Move(temp,path);
            owned=false;
        }finally {
            // Delete only the file actually created by this call; never mask the original error.
            if(owned)try {File.Delete(temp);}catch(IOException) {}catch(UnauthorizedAccessException) {}
        }
    }
    static bool OwnedMarker(string directory) {
        string marker=Path.Combine(directory,"cbreturn-owned.txt");Plain(directory);
        if(!File.Exists(marker)||(File.GetAttributes(marker)&FileAttributes.ReparsePoint)!=0||new FileInfo(marker).Length>1024)return false;
        string value=File.ReadAllText(marker);return value.StartsWith(Folder+" ",StringComparison.Ordinal)||value.StartsWith(LegacyFolder+" ",StringComparison.Ordinal);
    }
    static bool OwnedFeedMarker(string directory) {
        string marker=Path.Combine(directory,"cbreturn-owned.txt");Plain(directory);
        return File.Exists(marker)&&(File.GetAttributes(marker)&FileAttributes.ReparsePoint)==0&&new FileInfo(marker).Length<=1024
            &&File.ReadAllText(marker).StartsWith(FeedFolder+" ",StringComparison.Ordinal);
    }
    static void ValidateInitial(string file) {
        if(!File.Exists(file)||(File.GetAttributes(file)&FileAttributes.ReparsePoint)!=0||new FileInfo(file).Length>MaximumInitialBytes)
            throw new IOException("译文数据文件异常，未更改插件。");
    }
    static bool TemplateChanged(string target,Dictionary<string,byte[]> files) {
        foreach(var source in files) {
            if(source.Key=="Initial.lua")continue;string existing=Path.Combine(target,source.Key);
            if(!File.Exists(existing)||(File.GetAttributes(existing)&FileAttributes.ReparsePoint)!=0||Convert.ToBase64String(source.Value)!=Convert.ToBase64String(File.ReadAllBytes(existing)))return true;
        }
        return false;
    }
    static InstallRecord ReadInstallRecord(string file) {
        if((File.GetAttributes(file)&FileAttributes.ReparsePoint)!=0||new FileInfo(file).Length>8192)throw new IOException("安装记录异常，未更改插件。");
        try {return new JavaScriptSerializer().Deserialize<InstallRecord>(File.ReadAllText(file))??new InstallRecord();}
        catch {throw new IOException("安装记录无法读取，未更改插件。");}
    }
    static void ValidateSnapshot(string parent,string value,string kind) {
        if(value==null)return;
        if(!Regex.IsMatch(value,"^\\."+Folder+"-"+kind+"-[a-f0-9]{32}$")||!Directory.Exists(Path.Combine(parent,value)))throw new IOException("备份记录异常，未更改插件。");
        Plain(Path.Combine(parent,value));
    }
    static void CopyDirectory(string source,string destination) {
        Plain(source);Directory.CreateDirectory(destination);
        foreach(string file in Directory.GetFiles(source)) {if((File.GetAttributes(file)&FileAttributes.ReparsePoint)!=0)throw new IOException("插件包含链接，停止升级。");File.Copy(file,Path.Combine(destination,Path.GetFileName(file)));}
        foreach(string directory in Directory.GetDirectories(source)) {Plain(directory);CopyDirectory(directory,Path.Combine(destination,Path.GetFileName(directory)));}
    }
    static void ArchiveDescriptor(string directory) {
        string active=Path.Combine(directory,Descriptor),archived=Path.Combine(directory,ArchivedDescriptor);
        if(File.Exists(active)) {if(File.Exists(archived))throw new IOException("备份中存在冲突的插件描述文件，停止操作。");File.Move(active,archived);}
    }
    static void EnsureArchiveable(string directory) {if(File.Exists(Path.Combine(directory,ArchivedDescriptor)))throw new IOException("插件目录内存在保留的备份描述文件，未更改任何文件。");}
    static void RestoreDescriptor(string directory) {
        string active=Path.Combine(directory,Descriptor),archived=Path.Combine(directory,ArchivedDescriptor);
        if(File.Exists(archived)) {if(File.Exists(active))throw new IOException("恢复位置中存在冲突的插件描述文件。");File.Move(archived,active);}
    }
    public static void Install(string root) {
        Root(root);string target=Addon(root),parent=Path.GetDirectoryName(target),feedTarget=FeedAddon(root);Plain(target);Plain(feedTarget);
        var files=Distribution.ReadDisplayFiles();var feedFiles=Distribution.ReadFeedFiles();Directory.CreateDirectory(parent);
        string record=Path.Combine(parent,Folder+".install.json"),legacyTarget=Path.Combine(parent,LegacyFolder),legacyRecord=Path.Combine(parent,LegacyFolder+".install.json");
        bool existed=Directory.Exists(target),owned=existed&&File.Exists(record)&&OwnedMarker(target),feedExisted=Directory.Exists(feedTarget);
        if(File.Exists(record)&&!owned)throw new IOException("发现不匹配的安装记录，请先恢复原插件目录，未覆盖任何文件。");
        InstallRecord state=owned?ReadInstallRecord(record):new InstallRecord();ValidateSnapshot(parent,state.backup,"backup");ValidateSnapshot(parent,state.legacy,"legacy");
        if(File.Exists(feedTarget)||feedExisted&&(!owned||!state.feed||!OwnedFeedMarker(feedTarget)))
            throw new IOException("数据模块目录已被其他文件占用，未覆盖任何文件。");
        bool migrate=Directory.Exists(legacyTarget)&&File.Exists(legacyRecord)&&OwnedMarker(legacyTarget);
        if(migrate) {ReadInstallRecord(legacyRecord);if(state.legacy!=null)throw new IOException("已保留旧版迁移副本；请先在游戏中停用重复安装的 ChatBridgeReturn。");}
        if(existed)EnsureArchiveable(target);if(migrate)EnsureArchiveable(legacyTarget);if(feedExisted)EnsureArchiveable(feedTarget);
        bool changed=!owned||TemplateChanged(target,files),feedChanged=!state.feed||!feedExisted||TemplateChanged(feedTarget,feedFiles);
        if(!changed&&!feedChanged&&!migrate)return;
        string stage=Path.Combine(parent,"."+Folder+"-staging-"+Guid.NewGuid().ToString("N")),feedStage=Path.Combine(parent,"."+FeedFolder+"-staging-"+Guid.NewGuid().ToString("N"));
        string snapshot=null,feedSnapshot=null,legacySnapshot=null;bool activated=false,feedActivated=false,legacyMoved=false,legacyRecordMoved=false;byte[] priorRecord=File.Exists(record)?File.ReadAllBytes(record):null;
        try {
            if(owned)CopyDirectory(target,stage);else Directory.CreateDirectory(stage);
            foreach(var source in files) {string destination=Path.Combine(stage,source.Key);if(source.Key=="Initial.lua"&&File.Exists(destination))continue;File.WriteAllBytes(destination,source.Value);}
            if(!owned&&migrate) {string data=Path.Combine(legacyTarget,"Initial.lua");if(File.Exists(data)) {ValidateInitial(data);File.Copy(data,Path.Combine(stage,"Initial.lua"),true);}}
            ValidateInitial(Path.Combine(stage,"Initial.lua"));
            if(feedExisted)CopyDirectory(feedTarget,feedStage);else Directory.CreateDirectory(feedStage);
            foreach(var source in feedFiles)File.WriteAllBytes(Path.Combine(feedStage,source.Key),source.Value);
            File.Copy(Path.Combine(stage,"Initial.lua"),Path.Combine(feedStage,"Initial.lua"),true);
            if(existed) {string name="."+Folder+(owned?"-update-":"-backup-")+Guid.NewGuid().ToString("N");snapshot=Path.Combine(parent,name);Directory.Move(target,snapshot);ArchiveDescriptor(snapshot);if(!owned)state.backup=name;}
            if(feedExisted) {feedSnapshot=Path.Combine(parent,"."+FeedFolder+"-update-"+Guid.NewGuid().ToString("N"));Directory.Move(feedTarget,feedSnapshot);ArchiveDescriptor(feedSnapshot);}
            Directory.Move(stage,target);activated=true;Directory.Move(feedStage,feedTarget);feedActivated=true;
            if(migrate) {state.legacy="."+Folder+"-legacy-"+Guid.NewGuid().ToString("N");legacySnapshot=Path.Combine(parent,state.legacy);Directory.Move(legacyTarget,legacySnapshot);legacyMoved=true;ArchiveDescriptor(legacySnapshot);File.Move(legacyRecord,Path.Combine(legacySnapshot,"installation-record.json"));legacyRecordMoved=true;}
            state.feed=true;Atomic(record,new JavaScriptSerializer().Serialize(state));
        } catch {
            if(legacyRecordMoved)File.Move(Path.Combine(legacySnapshot,"installation-record.json"),legacyRecord);
            if(legacyMoved) {RestoreDescriptor(legacySnapshot);Directory.Move(legacySnapshot,legacyTarget);}
            string failed=Path.Combine(parent,"."+Folder+"-failed-"+Guid.NewGuid().ToString("N")),feedFailed=Path.Combine(parent,"."+FeedFolder+"-failed-"+Guid.NewGuid().ToString("N"));
            if(feedActivated) {Directory.Move(feedTarget,feedFailed);ArchiveDescriptor(feedFailed);}else if(Directory.Exists(feedStage)) {Directory.Move(feedStage,feedFailed);ArchiveDescriptor(feedFailed);}
            if(activated) {Directory.Move(target,failed);ArchiveDescriptor(failed);}else if(Directory.Exists(stage)) {Directory.Move(stage,failed);ArchiveDescriptor(failed);}
            if(feedSnapshot!=null&&Directory.Exists(feedSnapshot)) {RestoreDescriptor(feedSnapshot);Directory.Move(feedSnapshot,feedTarget);}
            if(snapshot!=null&&Directory.Exists(snapshot)) {RestoreDescriptor(snapshot);Directory.Move(snapshot,target);}
            if(priorRecord!=null)AtomicBytes(record,priorRecord);else if(File.Exists(record)) {Directory.CreateDirectory(failed);File.Move(record,Path.Combine(failed,"installation-record.json"));}
            throw;
        }
    }
    public static void Remove(string root) {
        Root(root);string target=Addon(root),parent=Path.GetDirectoryName(target),feedTarget=FeedAddon(root);Plain(target);Plain(feedTarget);string record=Path.Combine(parent,Folder+".install.json");
        if(!File.Exists(record)||!OwnedMarker(target))throw new IOException("没有找到 LB_Allods_ChatBridge 安装记录，未更改文件。");
        EnsureArchiveable(target);
        InstallRecord state=ReadInstallRecord(record);ValidateSnapshot(parent,state.backup,"backup");ValidateSnapshot(parent,state.legacy,"legacy");
        bool removeFeed=state.feed&&Directory.Exists(feedTarget);
        if(state.feed&&File.Exists(feedTarget)||removeFeed&&!OwnedFeedMarker(feedTarget))throw new IOException("数据模块安装记录不匹配，未更改任何文件。");
        if(removeFeed)EnsureArchiveable(feedTarget);
        string legacyTarget=Path.Combine(parent,LegacyFolder),legacyRecord=Path.Combine(parent,LegacyFolder+".install.json"),legacySnapshot=state.legacy==null?null:Path.Combine(parent,state.legacy);
        if(legacySnapshot!=null&&(Directory.Exists(legacyTarget)||File.Exists(legacyRecord)||!File.Exists(Path.Combine(legacySnapshot,"installation-record.json"))))throw new IOException("旧版恢复位置被占用，未卸载；请先处理重复旧版。");
        // Keep complete recoverable directories. Never recursively delete user data.
        string removed=Path.Combine(parent,"."+Folder+"-removed-"+Guid.NewGuid().ToString("N")),feedRemoved=Path.Combine(parent,"."+FeedFolder+"-removed-"+Guid.NewGuid().ToString("N"));
        bool backupRestored=false,legacyRestored=false,legacyRecordRestored=false,feedMoved=false;
        Directory.Move(target,removed);
        try {
            ArchiveDescriptor(removed);
            if(removeFeed) {Directory.Move(feedTarget,feedRemoved);feedMoved=true;ArchiveDescriptor(feedRemoved);}
            if(state.backup!=null) {Directory.Move(Path.Combine(parent,state.backup),target);backupRestored=true;RestoreDescriptor(target);}
            if(legacySnapshot!=null) {File.Move(Path.Combine(legacySnapshot,"installation-record.json"),legacyRecord);legacyRecordRestored=true;Directory.Move(legacySnapshot,legacyTarget);legacyRestored=true;RestoreDescriptor(legacyTarget);}
            File.Move(record,Path.Combine(removed,"installation-record.json"));
        } catch {
            if(legacyRestored) {ArchiveDescriptor(legacyTarget);Directory.Move(legacyTarget,legacySnapshot);}if(legacyRecordRestored)File.Move(legacyRecord,Path.Combine(legacySnapshot,"installation-record.json"));
            if(backupRestored) {ArchiveDescriptor(target);Directory.Move(target,Path.Combine(parent,state.backup));}
            if(feedMoved) {RestoreDescriptor(feedRemoved);Directory.Move(feedRemoved,feedTarget);}
            RestoreDescriptor(removed);Directory.Move(removed,target);throw;
        }
    }
    public static string Hex(string s) {
        var b=GameEncoding.GetBytes(s ?? "");var t=new StringBuilder(b.Length*2);
        foreach(byte v in b) t.Append(v.ToString("X2"));return t.ToString();
    }
    public static string HexDraft(string s) {
        try {var b=GameDraftEncoding.GetBytes(s??"");var t=new StringBuilder(b.Length*2);foreach(byte v in b)t.Append(v.ToString("X2"));return t.ToString();}
        catch(EncoderFallbackException) {throw new IOException("俄文草稿含游戏不支持的字符，未填入。请去掉表情或特殊符号后重试。");}
    }
    public static string Unhex(string s) {
        if(s.Length>16000 || s.Length%2!=0 || !Regex.IsMatch(s,@"\A[0-9A-Fa-f]*\z")) throw new FormatException();
        var b=new byte[s.Length/2];for(int i=0;i<b.Length;i++) b[i]=byte.Parse(s.Substring(i*2,2),NumberStyles.HexNumber);
        return GameEncoding.GetString(b);
    }
    static bool ValidRowId(string value) {return value!=null&&Regex.IsMatch(value,@"\A[A-Za-z0-9_-]{1,96}\z");}
    const long MaximumRowOrder=9000000000000000L;
    public static bool TryCapturedAt(string value,out long capturedAtMs) {
        capturedAtMs=0;return !String.IsNullOrEmpty(value)&&Regex.IsMatch(value,@"\A(?:0|[1-9][0-9]{0,15})\z")&&Int64.TryParse(value,NumberStyles.None,CultureInfo.InvariantCulture,out capturedAtMs)&&capturedAtMs<=ChatObjects.MaximumSafeInteger;
    }
    public static int NormalizeHistoryLimit(int value) {return value==160||value==320?value:80;}
    static string SafeEnum(string value,string pattern,string fallback) {return Regex.IsMatch(value??"",pattern)?value:fallback;}
    static string BoundedMetadata(string value,int maximum) {
        value=value??"";if(GameDraftEncoding.GetByteCount(value)>maximum||Regex.IsMatch(value,@"[\p{Cc}\p{Cf}\p{Zl}\p{Zp}]"))throw new IOException("聊天身份信息无效，未更新游戏文件。");return value;
    }
    static int TranslationRank(string state) {return state=="ready"?4:state=="failed"||state=="dropped"||state=="paused"?3:state=="original"?2:1;}
    public static List<Row> UpsertRows(IList<Row> existing,IEnumerable<Row> updates) {
        var result=new List<Row>();var indices=new Dictionary<string,int>(StringComparer.Ordinal);
        foreach(Row row in existing) {if(row==null)continue;Row copy=row.Clone();if(ValidRowId(copy.id)&&indices.ContainsKey(copy.id)) {result[indices[copy.id]]=copy;continue;}if(ValidRowId(copy.id))indices[copy.id]=result.Count;result.Add(copy);}
        foreach(Row row in updates) {if(row==null)continue;Row copy=row.Clone();int index;if(ValidRowId(copy.id)&&indices.TryGetValue(copy.id,out index)) {Row previous=result[index];if(TranslationRank(previous.translationState)>TranslationRank(copy.translationState))continue;if(previous.order>0)copy.order=previous.order;result[index]=copy;}else {if(ValidRowId(copy.id))indices[copy.id]=result.Count;result.Add(copy);}}
        result.Sort(delegate(Row left,Row right) {return left.order.CompareTo(right.order);});return result;
    }
    public static int NormalizeGameFontSize(int value) {return Math.Max(14,Math.Min(30,value))/2*2;}
    public static List<Row> ReadRows(string root) {
        string file=Path.Combine(Addon(root),"Initial.lua");Plain(Path.GetDirectoryName(file));
        var rows=new List<Row>();if(!File.Exists(file))return rows;
        if(new FileInfo(file).Length>MaximumInitialBytes)throw new IOException("译文数据文件过长。");
        string data=File.ReadAllText(file);
        var revision=Regex.Match(data,@"\brevision=""([A-Za-z0-9_-]{1,80})""");string oldRevision=revision.Success?revision.Groups[1].Value:"empty";
        bool oldestFirst=Regex.IsMatch(data,@"\browOrder=""oldest-first""");int index=0;
        foreach(Match m in Regex.Matches(data,@"\{who=""(?<who>[0-9A-F]*)"",orig=""(?<orig>[0-9A-F]*)"",zh=""(?<zh>[0-9A-F]*)""(?:,channel=(?<channel>-?\d+))?(?:,id=""(?<id>[^""\r\n]*)"")?(?:,order=(?<order>-?\d+))?(?:,capturedAtMs=(?<capturedAtMs>[^,}\r\n]{1,80}))?(?:,objects=""(?<objects>[0-9A-Fa-f,;]*)"",translatedObjects=""(?<translatedObjects>[0-9A-Fa-f,;]*)"")?(?:,direction=""(?<direction>in|out|none)"",recipient=""(?<recipient>[0-9A-F]{0,480})"",shard=""(?<shard>[0-9A-F]{0,480})"",senderUnique=""(?<senderUnique>[0-9A-F]{0,512})"",recipientUnique=""(?<recipientUnique>[0-9A-F]{0,512})"",kind=""(?<kind>whisper|player|system|npc|combat)"",translationState=""(?<translationState>original|pending|ready|failed|dropped|paused)"",sourceId=""(?<sourceId>[0-9A-F]{0,512})"",session=""(?<session>[0-9A-F]{0,512})""(?:,nativeStyle=""(?<nativeStyle>[^""\r\n]*)"")?(?:,nativeClass=""(?<nativeClass>[^""\r\n]*)"")?)?\}")) {
            index++;int channel=-1;if(m.Groups["channel"].Success)Int32.TryParse(m.Groups["channel"].Value,out channel);
            string id=m.Groups["id"].Success?m.Groups["id"].Value:null;if(!ValidRowId(id))id="legacy-"+oldRevision+"-"+index.ToString(CultureInfo.InvariantCulture);
            long order=0;if(m.Groups["order"].Success)Int64.TryParse(m.Groups["order"].Value,out order);if(order<0||order>MaximumRowOrder)order=0;
            long capturedAtMs=0;if(m.Groups["capturedAtMs"].Success&&!TryCapturedAt(m.Groups["capturedAtMs"].Value,out capturedAtMs))capturedAtMs=0;
            var row=new Row{id=id,order=order,capturedAtMs=capturedAtMs,channel=channel,who=Unhex(m.Groups["who"].Value),original=Unhex(m.Groups["orig"].Value),chinese=Unhex(m.Groups["zh"].Value),objects=m.Groups["objects"].Value,translatedObjects=m.Groups["translatedObjects"].Value,
                direction=m.Groups["direction"].Value,recipient=Unhex(m.Groups["recipient"].Value),shard=Unhex(m.Groups["shard"].Value),senderUnique=Unhex(m.Groups["senderUnique"].Value),recipientUnique=Unhex(m.Groups["recipientUnique"].Value),kind=m.Groups["kind"].Value,translationState=m.Groups["translationState"].Value,sourceId=Unhex(m.Groups["sourceId"].Value),session=Unhex(m.Groups["session"].Value),nativeStyle=CaptureProtocol.IsNativeStyleKey(m.Groups["nativeStyle"].Value)?m.Groups["nativeStyle"].Value:null,nativeClass=CaptureProtocol.IsNativeClass(m.Groups["nativeClass"].Value)?m.Groups["nativeClass"].Value:null};
            List<ChatObjectSpan> spans;if(!ChatObjects.TryRead(row.original,row.objects,out spans))row.objects=null;if(!ChatObjects.TryRead(row.chinese,row.translatedObjects,out spans))row.translatedObjects=null;rows.Add(row);
        }
        if(!oldestFirst)rows.Reverse();
        int historyLimit=80;var limitMatch=Regex.Match(data,@"\bhistoryLimit=(80|160|320)\b");if(limitMatch.Success)Int32.TryParse(limitMatch.Groups[1].Value,out historyLimit);rows=RetainHistory(rows,historyLimit);
        for(int i=0;i<rows.Count;i++)if(rows[i].order==0)rows[i].order=i+1;
        return rows;
    }
    // Hidden high-volume categories have their own retention caps so they do
    // not replace the entire player conversation while a filter is closed.
    public static List<Row> RetainHistory(IList<Row> values,int historyLimit=MaximumHistoryRows) {
        historyLimit=NormalizeHistoryLimit(historyLimit);
        var retained=new List<Row>();int routine=0,combat=0;
        for(int i=values.Count-1;i>=0&&retained.Count<historyLimit;i--) {
            Row row=values[i];bool isRoutine=row.channel==-10101||row.channel==-10102;
            bool isCombat=CaptureProtocol.IsCombatChannel(row.channel);
            if(isRoutine&&routine>=MaximumRoutineHistoryRows||isCombat&&combat>=MaximumCombatHistoryRows)continue;
            retained.Add(row);if(isRoutine)routine++;if(isCombat)combat++;
        }
        retained.Reverse();return retained;
    }
    static void AppendChannels(StringBuilder lua,string name,IList<int> channels) {
        var values=new SortedSet<int>();
        if(channels!=null)foreach(int channel in channels) {
            if(channel < -999999999 || channel > 999999999)continue;
            values.Add(channel);
        }
        while(values.Count>64)values.Remove(values.Max);
        lua.Append(",").Append(name).Append("={");
        foreach(int channel in values)lua.Append(channel.ToString(CultureInfo.InvariantCulture)).Append(',');
        lua.Append("}");
    }
    public static long UnixMilliseconds(DateTime value) {return (long)(value.ToUniversalTime()-new DateTime(1970,1,1,0,0,0,DateTimeKind.Utc)).TotalMilliseconds;}
    public static string Publish(string root, IList<Row> rows, bool capture, bool auto, int refreshSeconds=3, int gameFontSize=22, long settingsRevision=0, GameDraft draft=null,ComposeStatus compose=null,ServiceStatus service=null,IList<int> observedChannels=null,IList<int> hiddenChannels=null,long channelRevision=0,long highlightRevision=0,bool highlightEnabled=false,string highlightKeywords="",string highlightColor="gold",int queueCount=0,int queueCapacity=200,int oldestWaitSeconds=0,string queueState=null,bool showTimestamp=false,bool showChannel=true,bool showNickname=true,bool assistantConnected=false,long processingStartedAtMs=0,IList<Row> retainedRows=null,bool gameClockConfirmed=false,long gamePublishedAtMs=0,int historyLimit=MaximumHistoryRows,ReaderOptions notifications=null,string provider=TranslationServices.DefaultProvider,string providerAckRevision=null,ReaderClipboardStatus clipboard=null,string providerAckRequestId=null,long gameHeartbeatAtMs=0) {
        string target=Addon(root);Plain(target);
        if(!OwnedMarker(target)) throw new IOException("请先安装 LB_Allods_ChatBridge。");
        DateTime publishedUtc=DateTime.UtcNow;long publishedAtMs=UnixMilliseconds(publishedUtc);
        string revision=publishedUtc.ToString("yyyyMMddHHmmssfff")+Guid.NewGuid().ToString("N").Substring(0,4);
        refreshSeconds=Math.Max(2,Math.Min(60,refreshSeconds));gameFontSize=NormalizeGameFontSize(gameFontSize);settingsRevision=Math.Max(0,settingsRevision);channelRevision=Math.Max(0,Math.Min(channelRevision,9999999999999L));highlightRevision=Math.Max(0,Math.Min(highlightRevision,9999999999999L));
        queueCapacity=Math.Max(1,Math.Min(5000,queueCapacity));if(queueCount<0||queueCount>queueCapacity||oldestWaitSeconds<0||oldestWaitSeconds>359999)throw new IOException("翻译队列状态无效。");
        queueState=queueState??(capture?"idle":"paused");if(!Regex.IsMatch(queueState,@"\A(idle|waiting|processing|paused)\z"))throw new IOException("翻译队列状态无效。");
        if(processingStartedAtMs<0||processingStartedAtMs>publishedAtMs)throw new IOException("翻译处理时间无效。");
        if(gamePublishedAtMs<0||gamePublishedAtMs>ChatObjects.MaximumSafeInteger||gameClockConfirmed&&(!capture||!assistantConnected||gamePublishedAtMs==0)||!gameClockConfirmed&&gamePublishedAtMs!=0)throw new IOException("游戏时钟状态无效。");
        if(gameHeartbeatAtMs<0||gameHeartbeatAtMs>gamePublishedAtMs)throw new IOException("游戏心跳时间无效。");
        if(!capture) {queueState="paused";queueCount=0;oldestWaitSeconds=0;assistantConnected=false;}
        if(queueState!="processing")processingStartedAtMs=0;
        var highlightColors=new HashSet<string>(StringComparer.Ordinal){"gold","cyan","pink","green"};if(!highlightColors.Contains(highlightColor))throw new IOException("重点词颜色无效。");
        List<string> highlightTerms;try {highlightTerms=GameGlossary.ParseHighlightKeywords(highlightKeywords);}catch(ArgumentException ex) {throw new IOException("重点词设置无效。",ex);}
        string highlightHex=HexDraft(String.Join("\n",highlightTerms.ToArray()));
        if(String.IsNullOrEmpty(provider))provider=TranslationServices.DefaultProvider;
        if(Array.IndexOf(TranslationServices.ProviderIds,provider)<0)throw new IOException("翻译服务无效。");
        if(providerAckRevision!=null&&!Regex.IsMatch(providerAckRevision,@"\A[a-zA-Z0-9_-]{1,80}\z"))throw new IOException("翻译服务确认标识无效。");
        if(providerAckRequestId!=null&&(providerAckRevision==null||!Regex.IsMatch(providerAckRequestId,@"\A[a-f0-9]{32}\z")))throw new IOException("翻译服务请求确认标识无效。");
        var lua=new StringBuilder("-- Generated data only; never contains API credentials.\nGlobal(\"CBReturnData\",{revision=\""+revision+"\",capture="+(capture?"true":"false")+",auto="+(auto?"true":"false")+",provider=\""+provider+"\",refreshSeconds="+refreshSeconds+",settingsRevision="+settingsRevision.ToString(CultureInfo.InvariantCulture)+",highlightRevision="+highlightRevision.ToString(CultureInfo.InvariantCulture)+",queueState=\""+queueState+"\",queueCount="+queueCount+",queueCapacity="+queueCapacity+",oldestWaitSeconds="+oldestWaitSeconds+",channelRevision="+channelRevision.ToString(CultureInfo.InvariantCulture));
        long sequence=System.Threading.Interlocked.Increment(ref publicationSequence);if(sequence<=0||sequence>ChatObjects.MaximumSafeInteger)throw new IOException("发布序号已用尽，请重新启动助手。");
        lua.Append(",publicationSession=\"").Append(PublicationSession).Append("\",publicationSequence=").Append(sequence.ToString(CultureInfo.InvariantCulture));
        if(providerAckRevision!=null)lua.Append(",providerAckRevision=\"").Append(providerAckRevision).Append("\"");
        if(providerAckRequestId!=null)lua.Append(",providerAckRequestId=\"").Append(providerAckRequestId).Append("\"");
        if(clipboard!=null) {
            if(!Regex.IsMatch(clipboard.Session??"",@"\A[a-f0-9]{32}\z"))throw new IOException("复制会话无效。");
            lua.Append(",clipboardSession=\"").Append(clipboard.Session).Append("\"");
            if(clipboard.GamePublishedAtMs<0||clipboard.GamePublishedAtMs>ChatObjects.MaximumSafeInteger)throw new IOException("复制会话时间无效。");
            lua.Append(",clipboardGamePublishedAtMs=").Append(clipboard.GamePublishedAtMs.ToString(CultureInfo.InvariantCulture));
            if(clipboard.Id!=null) {
                if(!Regex.IsMatch(clipboard.Id,@"\A[a-f0-9]{32}\z")||!Regex.IsMatch(clipboard.State??"",@"\A(copied|failed|missing)\z"))throw new IOException("复制状态无效。");
                lua.Append(",clipboardRequestId=\"").Append(clipboard.Id).Append("\",clipboardState=\"").Append(clipboard.State).Append("\"");
            }
        }
        lua.Append(",publishedAtMs=").Append(publishedAtMs.ToString(CultureInfo.InvariantCulture))
           .Append(",assistantConnected=").Append(capture&&assistantConnected?"true":"false")
           .Append(",processingStartedAtMs=").Append(processingStartedAtMs.ToString(CultureInfo.InvariantCulture))
           .Append(",gameClockConfirmed=").Append(gameClockConfirmed?"true":"false")
           .Append(",gamePublishedAtMs=").Append(gamePublishedAtMs.ToString(CultureInfo.InvariantCulture))
           .Append(",gameHeartbeatAtMs=").Append(gameHeartbeatAtMs.ToString(CultureInfo.InvariantCulture));
        historyLimit=NormalizeHistoryLimit(historyLimit);notifications=notifications??new ReaderOptions();
        lua.Append(",historyLimit=").Append(historyLimit).Append(",notifications={social=").Append(notifications.social?"true":"false").Append(",progress=").Append(notifications.progress?"true":"false").Append(",partyLoot=").Append(notifications.partyLoot?"true":"false").Append("}");
        AppendChannels(lua,"observedChannels",observedChannels);AppendChannels(lua,"hiddenChannels",null);
        if(service!=null) {
            string message=service.Message??"";
            if(!Regex.IsMatch(service.State??"",@"\A(error|warning)\z")||String.IsNullOrWhiteSpace(message)||GameDraftEncoding.GetByteCount(message)>500||Regex.IsMatch(message,@"[\p{Cc}\p{Cf}\p{Zl}\p{Zp}]"))throw new IOException("翻译服务状态无效。");
            lua.Append(",serviceState=\"").Append(service.State).Append("\",serviceMessageGbk=\"").Append(Hex(message)).Append("\"");
        }
        long remaining=draft==null?0:draft.RemainingMs(publishedUtc);if(!capture||remaining<=0||draft!=null&&!draft.CanPublish(compose))draft=null;
        if(draft!=null) {
            if(!Regex.IsMatch(draft.Id,@"\A[a-f0-9]{32}\z")||draft.Gbk.Length>16000)throw new IOException("聊天草稿无法编码，未填入游戏。");
            lua.Append(",gameEncoding=936,draftRevision=\"").Append(draft.Id).Append("\",draftGbk=\"").Append(draft.Gbk).Append("\"");
            lua.Append(",draftExpiresAtMs=").Append(UnixMilliseconds(draft.ExpiresUtc).ToString(CultureInfo.InvariantCulture));
            lua.Append(",draftGameExpiresAtMs=").Append(draft.GameDeadline(gameClockConfirmed,gamePublishedAtMs,remaining).ToString(CultureInfo.InvariantCulture));
        }
        if(compose!=null) {
            if(!Regex.IsMatch(compose.Id,@"\A[a-f0-9]{32}\z")||!Regex.IsMatch(compose.State,@"\A(queued|processing|ready|complete|failed|cancelled)\z"))throw new IOException("中文发言状态无效。");
            lua.Append(",composeRequestId=\"").Append(compose.Id).Append("\",composeState=\"").Append(compose.State)
               .Append("\",composeLanguage=\"").Append(TranslationServices.NormalizeGameLanguage(compose.Language))
               .Append("\",composeMessageGbk=\"").Append(Hex(compose.Message)).Append("\",composeInputGbk=\"").Append(String.IsNullOrEmpty(compose.Input)?"":HexDraft(ComposeRequest.ValidateInput(compose.Input))).Append("\"");
            if(draft!=null&&draft.ComposeRequestId==compose.Id&&draft.Id==compose.DraftRevision)lua.Append(",composeDraftRevision=\"").Append(draft.Id).Append("\"");
        }
        lua.Append(",settings={fontSize=").Append(gameFontSize).Append(",showTimestamp=").Append(showTimestamp?"true":"false").Append(",showChannel=").Append(showChannel?"true":"false").Append(",showNickname=").Append(showNickname?"true":"false").Append(",highlightEnabled=").Append(highlightEnabled?"true":"false").Append(",highlightKeywordsGbk=\"").Append(highlightHex).Append("\",highlightColor=\"").Append(highlightColor).Append("\"},rowOrder=\"oldest-first\",rows={\n");
        var ids=new HashSet<string>(StringComparer.Ordinal);var retained=RetainHistory(rows,historyLimit);var encodedRows=new List<string>();
        int payloadBytes=Encoding.UTF8.GetByteCount(lua.ToString())+Encoding.UTF8.GetByteCount("}})\n");
        for(int i=0;i<retained.Count;i++) {
            Row r=retained[i];if(!ValidRowId(r.id)||!ids.Add(r.id)) {r.id=Guid.NewGuid().ToString("N");ids.Add(r.id);}
            if(r.order<=0||r.order>MaximumRowOrder)r.order=i+1;
            string cached;if(r.TryEncoded(out cached)) {encodedRows.Add(cached);payloadBytes+=cached.Length;continue;} // emitted row syntax/hex is ASCII only
            if(r.capturedAtMs<0||r.capturedAtMs>ChatObjects.MaximumSafeInteger)throw new IOException("聊天时间无效，未更新游戏文件。");
            string who=Hex(r.who),original=Hex(r.original),chinese=Hex(r.chinese);
            if(who.Length>16000||original.Length>16000||chinese.Length>16000)throw new IOException("译文字段超过安全大小上限，未更新游戏文件。");
            ChatObjects.Read(r.original,r.objects);ChatObjects.Read(r.chinese,r.translatedObjects);
            if(!String.IsNullOrEmpty(r.nativeStyle)&&!CaptureProtocol.IsNativeStyleKey(r.nativeStyle))throw new IOException("聊天颜色分类无效，未更新游戏文件。");
            if(!String.IsNullOrEmpty(r.nativeClass)&&!CaptureProtocol.IsNativeClass(r.nativeClass))throw new IOException("聊天文字颜色无效，未更新游戏文件。");
            string direction=SafeEnum(r.direction,@"\A(in|out|none)\z","none"),kind=SafeEnum(r.kind,@"\A(whisper|player|system|npc|combat)\z",CaptureProtocol.IsNpcChannel(r.channel)?"npc":CaptureProtocol.IsCombatChannel(r.channel)?"combat":CaptureProtocol.IsSystemChannel(r.channel)?"system":"player"),state=SafeEnum(r.translationState,@"\A(original|pending|ready|failed|dropped|paused)\z","original");
            string encoded="{who=\""+who+"\",orig=\""+original+"\",zh=\""+chinese+"\",channel="+r.channel+",id=\""+r.id+"\",order="+r.order.ToString(CultureInfo.InvariantCulture)+",capturedAtMs="+r.capturedAtMs.ToString(CultureInfo.InvariantCulture)+",objects=\""+(r.objects??"")+"\",translatedObjects=\""+(r.translatedObjects??"")+"\",direction=\""+direction+"\",recipient=\""+Hex(BoundedMetadata(r.recipient,240))+"\",shard=\""+Hex(BoundedMetadata(r.shard,240))+"\",senderUnique=\""+Hex(BoundedMetadata(r.senderUnique,256))+"\",recipientUnique=\""+Hex(BoundedMetadata(r.recipientUnique,256))+"\",kind=\""+kind+"\",translationState=\""+state+"\",sourceId=\""+Hex(BoundedMetadata(r.sourceId,256))+"\",session=\""+Hex(BoundedMetadata(r.session,256))+"\""+(String.IsNullOrEmpty(r.nativeStyle)?"":",nativeStyle=\""+r.nativeStyle+"\"")+(String.IsNullOrEmpty(r.nativeClass)?"":",nativeClass=\""+r.nativeClass+"\"")+"},\n";
            r.CacheEncoded(encoded);encodedRows.Add(encoded);payloadBytes+=encoded.Length;
        }
        // Keep whole newest records. Never shorten text or object identities.
        while(payloadBytes>MaximumInitialBytes&&encodedRows.Count>1) {
            payloadBytes-=Encoding.UTF8.GetByteCount(encodedRows[0]);encodedRows.RemoveAt(0);retained.RemoveAt(0);
        }
        if(payloadBytes>MaximumInitialBytes)throw new IOException("译文数据超过安全大小上限，未更新游戏文件。");
        foreach(string encoded in encodedRows)lua.Append(encoded);
        lua.Append("}})\n");string payload=lua.ToString();
        if(Encoding.UTF8.GetByteCount(payload)>MaximumInitialBytes)throw new IOException("译文数据超过安全大小上限，未更新游戏文件。");
        string initial=Path.Combine(target,"Initial.lua"),feedTarget=FeedAddon(root),feedInitial=Path.Combine(feedTarget,"Initial.lua");Plain(feedTarget);
        bool mirror=Directory.Exists(feedTarget);string installRecord=Path.Combine(Path.GetDirectoryName(target),Folder+".install.json");
        bool feedRecorded=File.Exists(installRecord)&&ReadInstallRecord(installRecord).feed;
        if(File.Exists(feedTarget)||feedRecorded&&!mirror||mirror&&(!feedRecorded||!OwnedFeedMarker(feedTarget)))throw new IOException("数据模块安装记录不匹配，请重新安装插件。");
        byte[] priorInitial=null;
        if(mirror) {ValidateInitial(initial);ValidateInitial(feedInitial);priorInitial=File.ReadAllBytes(initial);}
        Atomic(initial,payload);
        if(mirror) {
            try {Atomic(feedInitial,payload);}
            catch {AtomicBytes(initial,priorInitial);throw;}
        }
        if(retainedRows!=null) {retainedRows.Clear();foreach(Row row in retained)retainedRows.Add(row);}
        return revision;
    }
    public static async Task<string> Translate(string input, string endpoint, string model, string key, System.Threading.CancellationToken cancellation=default(System.Threading.CancellationToken)) {
        cancellation.ThrowIfCancellationRequested();
        if(String.IsNullOrWhiteSpace(input) || input.Length>1500) throw new ArgumentException("请填写 1 至 1500 个字符。");
        if(TranslationLanguage.ShouldSkipChinese(input))return input;
        string exact;if(GameGlossary.TryTranslateExact(input,out exact))return exact;
        if(!DeepSeekSettings.ValidKey(key))throw new ArgumentException("请先在首页粘贴 DeepSeek 密钥；接口和模型已经配好。");
        Uri uri;
        if(!Uri.TryCreate(endpoint,UriKind.Absolute,out uri) || uri.Scheme!="https" || !String.IsNullOrEmpty(uri.UserInfo))
            throw new ArgumentException("AI 接口必须是有效的 HTTPS 地址。");
        var json=new JavaScriptSerializer();
        if(uri.AbsoluteUri!=DeepSeekSettings.Endpoint||model!=DeepSeekSettings.Model)throw new ArgumentException("请使用程序预设的 DeepSeek 服务。");
        byte[] payload=Encoding.UTF8.GetBytes(DeepSeekSettings.RequestBody(input));
        var req=(HttpWebRequest)WebRequest.Create(uri);req.Method="POST";req.ContentType="application/json";
        req.UserAgent="LB_Allods_ChatBridge/"+Distribution.Version;req.AllowAutoRedirect=false;req.Timeout=45000;req.ReadWriteTimeout=45000;
        if(!String.IsNullOrEmpty(key)) req.Headers["Authorization"]="Bearer "+key;
        using(var registration=cancellation.Register(delegate {req.Abort();}))
        using(var timer=new System.Threading.Timer(delegate {req.Abort();},null,45000,System.Threading.Timeout.Infinite)) {
            try {
                using(var stream=await req.GetRequestStreamAsync()) await stream.WriteAsync(payload,0,payload.Length);
                using(var response=(HttpWebResponse)await req.GetResponseAsync()) {
                    if(response.StatusCode!=HttpStatusCode.OK) throw new DeepSeekException((int)response.StatusCode,"AI HTTP "+(int)response.StatusCode);
                    string raw;using(var stream=response.GetResponseStream())using(var memory=new MemoryStream()) {
                        byte[] chunk=new byte[4096];int count;
                        while((count=await stream.ReadAsync(chunk,0,chunk.Length))>0) {cancellation.ThrowIfCancellationRequested();memory.Write(chunk,0,count);if(memory.Length>131072) throw new IOException("AI 响应过长。");}
                        cancellation.ThrowIfCancellationRequested();
                        raw=Encoding.UTF8.GetString(memory.ToArray());
                    }
                    var obj=json.Deserialize<Dictionary<string,object>>(raw);
                    var choices=(System.Collections.IList)obj["choices"];
                    var choice=(Dictionary<string,object>)choices[0];var message=(Dictionary<string,object>)choice["message"];
                    string result=(message["content"] as string ?? "").Trim();
                    if(result.Length==0 || result.Length>2500 || !Regex.IsMatch(result,@"[\u3400-\u9fff]"))
                        throw new IOException("AI 没有返回可用的中文，未发布本次结果。");
                    return result.Replace("\r"," ").Replace("\n"," ");
                }
            } catch(WebException ex) {
                cancellation.ThrowIfCancellationRequested();var response=ex.Response as HttpWebResponse;int status=response==null?0:(int)response.StatusCode;
                if(response!=null)response.Dispose();
                throw new DeepSeekException(status,status==401?"已暂停：DeepSeek 密钥无效，请在首页重新粘贴后再开始。":status==402?"已暂停：DeepSeek 余额不足，请充值后再开始。":status==429?"DeepSeek 暂时繁忙，程序会稍后重试。":"DeepSeek 暂未连接"+(status>0?"（HTTP "+status+"）":"（连接或超时）")+"，请检查网络后再试。");
            }catch {cancellation.ThrowIfCancellationRequested();throw;}
        }
    }
    public static Task<string> TranslateToGame(string input,string endpoint,string model,string key,System.Threading.CancellationToken cancellation) {return TranslateToGame(input,endpoint,model,key,"ru",cancellation);}
    public static async Task<string> TranslateToGame(string input,string endpoint,string model,string key,string targetLanguage,System.Threading.CancellationToken cancellation) {
        cancellation.ThrowIfCancellationRequested();targetLanguage=TranslationServices.NormalizeGameLanguage(targetLanguage);
        if(String.IsNullOrWhiteSpace(input)||input.Length>1500)throw new ArgumentException("请输入 1 至 1500 个字符。");
        if(!DeepSeekSettings.ValidKey(key))throw new ArgumentException("请先在首页粘贴 DeepSeek 密钥；接口和模型已经配好。");
        Uri uri;if(!Uri.TryCreate(endpoint,UriKind.Absolute,out uri)||uri.Scheme!="https"||!String.IsNullOrEmpty(uri.UserInfo)||uri.AbsoluteUri!=DeepSeekSettings.Endpoint||model!=DeepSeekSettings.Model)throw new ArgumentException("请使用程序预设的 DeepSeek 服务。");
        cancellation.ThrowIfCancellationRequested();
        byte[] payload=Encoding.UTF8.GetBytes(DeepSeekSettings.GameRequestBody(input,targetLanguage));
        var req=(HttpWebRequest)WebRequest.Create(uri);req.Method="POST";req.ContentType="application/json";req.UserAgent="LB_Allods_ChatBridge/"+Distribution.Version;req.AllowAutoRedirect=false;req.Timeout=45000;req.ReadWriteTimeout=45000;req.Headers["Authorization"]="Bearer "+key;
        using(var cancellationRegistration=cancellation.Register(delegate {req.Abort();}))
        using(var timer=new System.Threading.Timer(delegate {req.Abort();},null,45000,System.Threading.Timeout.Infinite)) {
            try {
                using(var stream=await req.GetRequestStreamAsync())await stream.WriteAsync(payload,0,payload.Length);
                using(var response=(HttpWebResponse)await req.GetResponseAsync()) {
                    if(response.StatusCode!=HttpStatusCode.OK)throw new DeepSeekException((int)response.StatusCode,"DeepSeek 没有返回可用的"+TranslationServices.GameLanguageName(targetLanguage)+"草稿。");
                    using(var stream=response.GetResponseStream())using(var memory=new MemoryStream()) {
                        byte[] chunk=new byte[4096];int count;
                        while((count=await stream.ReadAsync(chunk,0,chunk.Length))>0) {cancellation.ThrowIfCancellationRequested();memory.Write(chunk,0,count);if(memory.Length>131072)throw new IOException("AI 响应过长。");}
                        cancellation.ThrowIfCancellationRequested();string content;
                        try {var obj=new JavaScriptSerializer().Deserialize<Dictionary<string,object>>(Encoding.UTF8.GetString(memory.ToArray()));var choices=(System.Collections.IList)obj["choices"];var choice=(Dictionary<string,object>)choices[0];var message=(Dictionary<string,object>)choice["message"];content=message["content"] as string;}
                        catch(Exception ex) {if(ex is OutOfMemoryException||ex is StackOverflowException)throw;throw new IOException("DeepSeek 返回格式异常，未填入游戏。");}
                        return TranslationServices.ValidateGameDraft(content,targetLanguage);
                    }
                }
            } catch(WebException ex) {cancellation.ThrowIfCancellationRequested();var response=ex.Response as HttpWebResponse;int status=response==null?0:(int)response.StatusCode;if(response!=null)response.Dispose();throw new DeepSeekException(status,status==401?"DeepSeek 密钥无效，请在首页重新粘贴后再开始。":status==402?"DeepSeek 余额不足，请充值后再开始。":status==429?"DeepSeek 暂时繁忙，请稍后重试。":"DeepSeek 暂未连接，请稍后重试。");}
            catch {cancellation.ThrowIfCancellationRequested();throw;}
        }
    }
}
public static class Program {
    [STAThread] public static int Main(string[] args) {
        ServicePointManager.SecurityProtocol=SecurityProtocolType.Tls12;
        try {
            if(args.Length==2&&args[0]=="--install-only") {Bridge.Install(Bridge.Root(args[1]));Console.WriteLine("LB_Allods_ChatBridge installed/upgraded; existing data preserved; no game process started.");return 0;}
            if(args.Length==1&&args[0]=="--history-tests") {HistoryTests.Run();return 0;}
            if(args.Length==1&&args[0]=="--draft-tests") {HistoryTests.RunDraftLifecycle();return 0;}
            if(args.Length==1&&args[0]=="--compose-tests") {Application.EnableVisualStyles();Application.SetCompatibleTextRenderingDefault(false);using(var app=new App(null,false,true))app.RunComposeLifecycleTests();return 0;}
            if(args.Length==1&&args[0]=="--object-tests") {ChatObjectTests.Run();return 0;}
            if(args.Length==1&&args[0]=="--transport-tests") {TransportTests.Run();return 0;}
            if(args.Length==1&&args[0]=="--reader-tests") {ReaderLibraryTests.Run();return 0;}
            if(args.Length==1&&args[0]=="--package-tests") {Distribution.RunPackageTests();return 0;}
            if(args.Length==1&&args[0]=="--discovery-tests") {DiscoveryTests.Run();return 0;}
            if(args.Length==1&&args[0]=="--provider-switch-tests") {Application.EnableVisualStyles();Application.SetCompatibleTextRenderingDefault(false);using(var app=new App(null,false,true))app.RunProviderSwitchTests();return 0;}
            if(args.Length==1&&args[0]=="--provider-tests") {TranslationServices.RunTests();return 0;}
            if(args.Length==1&&args[0]=="--cache-tests") {TranslationCache.RunTests();return 0;}
            if(args.Length==1&&args[0]=="--diagnostics-tests") {RuntimeDiagnostics.RunTests();return 0;}
            if(args.Length==1&&args[0]=="--lifetime-tests") {Application.EnableVisualStyles();Application.SetCompatibleTextRenderingDefault(false);AppLifetime.RunTests();return 0;}
            if(args.Length==2&&args[0]=="--ui-fixture") {Application.EnableVisualStyles();Application.SetCompatibleTextRenderingDefault(false);using(var app=new App(null,false,true))app.CaptureFixture(args[1]);return 0;}
            if(args.Length>=1&&args[0]=="--probe") {
                string provider=args.Length>=2?TranslationServices.NormalizeProvider(args[1]):TranslationServices.DefaultProvider;
                string result=TranslationServices.Translate("Hello, friend. Where is the group meeting?",provider,TranslationServices.RequiresKey(provider)?Environment.GetEnvironmentVariable("DEEPSEEK_API_KEY")??"":"").GetAwaiter().GetResult();
                Console.WriteLine(new JavaScriptSerializer().Serialize(new{ok=true,chinese=result,key_saved=false,synthetic_only=true}));return 0;
            }
            if(args.Length==3&&args[0]=="--prepare") {
                string root=Bridge.Root(args[1]);Bridge.Install(root);
                string result=Bridge.Translate(args[2],DeepSeekSettings.Endpoint,DeepSeekSettings.Model,Environment.GetEnvironmentVariable("DEEPSEEK_API_KEY")??"").GetAwaiter().GetResult();
                string revision=Bridge.Publish(root,new[]{new Row{who="AI TEST",original=args[2],chinese=result}},false,false);
                Console.WriteLine(new JavaScriptSerializer().Serialize(new{ok=true,revision=revision,chinese=result,key_saved=false,game_rendered=false}));return 0;
            }
            if(args.Length==2&&args[0]=="--fixture") {
                string root=Bridge.Root(args[1]);Bridge.Install(root);
                string revision=Bridge.Publish(root,new[]{new Row{who="Player",original="\"}); error('INJECTED'); --",chinese="你好，朋友。"}},false,false);
                Bridge.Publish(root,new[]{new Row{who="Player",original="\"}); error('INJECTED'); --",chinese="你好，朋友。"}},false,false);
                var loaded=Bridge.ReadRows(root);if(loaded.Count!=1||loaded[0].chinese!="你好，朋友。")throw new Exception("History roundtrip failed");
                Console.WriteLine(new JavaScriptSerializer().Serialize(new{ok=true,revision=revision,roundtrip=Bridge.Unhex(Bridge.Hex("你好，朋友。"))}));return 0;
            }
            if(args.Length==2&&args[0]=="--remove-fixture") {
                Bridge.Remove(args[1]);Console.WriteLine("removed");return 0;
            }
            bool opened=args.Length>=2&&args[0]=="--open";
            using(var instance=GuiInstance.Enter()) {if(!instance.IsOwner)return 0;Application.EnableVisualStyles();Application.SetCompatibleTextRenderingDefault(false);using(var app=new App(opened?args[1]:null,opened&&args.Length==3&&args[2]=="--capture")) {instance.Bind(app);Application.Run(app);}}return 0;
        }catch(Exception ex){Console.Error.WriteLine(ex.Message);return 1;}
    }
}
}

namespace ChatBridgeReturn {
public static class HistoryTests {
    static void Check(bool condition,string message) {if(!condition)throw new InvalidOperationException("History fixture: "+message);}
    static string Line(string name,int channel=-1,string extra="") {return "{who=\""+Bridge.Hex(name)+"\",orig=\""+Bridge.Hex("same original")+"\",zh=\""+Bridge.Hex("相同译文")+"\",channel="+channel+extra+"},\n";}
    static void NativeStyleHistoryFixture(string root,string file) {
        var styled=new Row{id="native-color",channel=-10101,original="money fixture",chinese="money fixture",nativeStyle="system_money_avatar",nativeClass="LogColorLightRed",order=1};
        var rows=new[]{styled,new Row{id="legacy-color",channel=-10100,original="legacy fixture",chinese="legacy fixture",order=2},new Row{id="future-color",channel=-10100,original="future fixture",chinese="future fixture",nativeStyle="future_native_color",order=3}};
        Bridge.Publish(root,rows,true,true);string payload=File.ReadAllText(file);var read=Bridge.ReadRows(root);
        Check(read.Count==3&&read[0].nativeStyle=="system_money_avatar"&&read[1].nativeStyle==null&&read[2].nativeStyle=="future_native_color"&&read[0].channel==-10101,"native color history lost keys, invented a legacy key or changed classification");
        Check(read[0].nativeClass=="LogColorLightRed"&&read[1].nativeClass==null&&read[2].nativeClass==null&&Regex.Matches(payload,",nativeClass=").Count==1,"native class history lost its independent value or invented legacy metadata");
        Check(Regex.Matches(payload,",nativeStyle=").Count==2,"legacy history was given an empty native color field");
        Bridge.Publish(root,read,false,true);Check(Bridge.ReadRows(root)[0].nativeStyle=="system_money_avatar"&&Bridge.ReadRows(root)[0].nativeClass=="LogColorLightRed","restart/republish discarded native filter/class");payload=File.ReadAllText(file);
        foreach(string bad in new[]{"LogColorYellow","system.notice","system notice","<span>","system_notice\"",new String('a',81)}) {
            styled.nativeStyle=bad;bool rejected=false;try {Bridge.Publish(root,new[]{styled},true,true);}catch(IOException) {rejected=true;}
            Check(rejected&&File.ReadAllText(file)==payload,"invalid native color replaced existing history");
        }
        foreach(string bad in new[]{"LogColorYellow","<span>",new String('a',81)}) {
            File.WriteAllText(file,payload.Replace("nativeStyle=\"system_money_avatar\"","nativeStyle=\""+bad+"\""));read=Bridge.ReadRows(root);
            Check(read.Count==3&&read[0].nativeStyle==null&&read[0].original=="money fixture"&&read[2].nativeStyle=="future_native_color","invalid persisted native color removed source text or survived validation");
        }
        styled.nativeStyle="system_money_avatar";File.WriteAllText(file,payload);
        foreach(string bad in new[]{"LogColorUnknown","logcolorlightred","system_warning","<span>","LogColorLightRed\"",new String('a',81)}) {
            styled.nativeClass=bad;bool rejected=false;try {Bridge.Publish(root,new[]{styled},true,true);}catch(IOException) {rejected=true;}
            Check(rejected&&File.ReadAllText(file)==payload,"invalid explicit class replaced existing history");
        }
        foreach(string bad in new[]{"LogColorUnknown","logcolorlightred","<span>",new String('a',81)}) {
            File.WriteAllText(file,payload.Replace("nativeClass=\"LogColorLightRed\"","nativeClass=\""+bad+"\""));read=Bridge.ReadRows(root);
            Check(read.Count==3&&read[0].nativeClass==null&&read[0].nativeStyle=="system_money_avatar"&&read[0].original=="money fixture","invalid persisted explicit class removed source text/filter or survived validation");
        }
        styled.nativeStyle=null;styled.nativeClass="LogColorLightRed";Bridge.Publish(root,new[]{styled},true,true);read=Bridge.ReadRows(root);
        Check(read.Count==1&&read[0].nativeStyle==null&&read[0].nativeClass=="LogColorLightRed","class-only history field requires a fabricated native filter");
        Console.WriteLine("PASS: independent native filter/class history/restart/class-only roundtrip, no fabricated legacy metadata, invalid metadata atomic rejection and text-preserving invalid-history fallback");
    }
    static void PublicationResilienceFixture(string root,string file) {
        string conflict=Path.Combine(root,"atomic-target"),unrelated=conflict+".another.new";Directory.CreateDirectory(conflict);File.WriteAllText(unrelated,"keep");
        foreach(bool binary in new[]{false,true}) {bool failed=false;try {if(binary)Bridge.AtomicBytes(conflict,new byte[]{7});else Bridge.Atomic(conflict,"private fixture");}catch(IOException){failed=true;}catch(UnauthorizedAccessException){failed=true;}
            Check(failed&&File.Exists(unrelated)&&Directory.GetFiles(root,"atomic-target.*.new").Length==1,"Atomic failure leaked its temporary file or removed another writer's file");}
        var row=new Row{id="cached",original="original",chinese="初稿",order=1};var work=new[]{row};var draft=new GameDraft("1234","en");long gameMs=Bridge.UnixMilliseconds(DateTime.UtcNow.AddHours(8));
        Bridge.Publish(root,work,true,true,draft:draft);string first=File.ReadAllText(file),a,b;Check(first.Contains("draftGameExpiresAtMs=0")&&row.TryEncoded(out a),"Unknown game clock was invented or the validated row was not cached");
        Bridge.Publish(root,work,true,true,draft:draft,assistantConnected:true,gameClockConfirmed:true,gamePublishedAtMs:gameMs);string second=File.ReadAllText(file);a=null;b=null;Check(row.TryEncoded(out a),"Encoded row missing");
        Bridge.Publish(root,work,true,true,draft:draft,assistantConnected:true,gameClockConfirmed:true,gamePublishedAtMs:gameMs+10000);string third=File.ReadAllText(file);Check(row.TryEncoded(out b)&&Object.ReferenceEquals(a,b),"Heartbeat re-encoded an unchanged row");
        string session=Regex.Match(first,@"publicationSession=""([a-f0-9]{32})""").Groups[1].Value;Func<string,string,long> field=delegate(string data,string key) {return Int64.Parse(Regex.Match(data,key+@"=(\d+)").Groups[1].Value,CultureInfo.InvariantCulture);};
        Check(session.Length==32&&second.Contains(session)&&third.Contains(session)&&field(first,"publicationSequence")<field(second,"publicationSequence")&&field(second,"publicationSequence")<field(third,"publicationSequence"),"Publication session/sequence changed or repeated");
        Check(field(second,"draftExpiresAtMs")==Bridge.UnixMilliseconds(draft.ExpiresUtc)&&field(second,"draftGameExpiresAtMs")>gameMs&&field(second,"draftGameExpiresAtMs")<=gameMs+90000&&field(second,"draftGameExpiresAtMs")==field(third,"draftGameExpiresAtMs"),"Heartbeat renewed draft lifetime or lost the bound game clock");
        row.chinese="新译文";Check(!row.TryEncoded(out b),"Row cache returned stale translation");Bridge.Publish(root,work,false,true,draft:draft);Check(Bridge.ReadRows(root)[0].chinese==row.chinese&&!File.ReadAllText(file).Contains("draftRevision="),"Changed row or paused draft escaped the serializer");
        row.nativeClass="not-valid";bool invalid=false;try{Bridge.Publish(root,work,true,true);}catch(IOException){invalid=true;}Check(invalid,"Cache skipped revalidation of changed metadata");
        Console.WriteLine("PASS: per-file atomic cleanup, bounded row encoding reuse and invalidation, monotonic publication session/sequence, fixed draft game/UTC expiry");
    }
    public static void RunDraftLifecycle() {
        string root=Path.Combine(Path.GetTempPath(),"lb-draft-lifecycle-"+Guid.NewGuid().ToString("N"));
        try {
            Directory.CreateDirectory(Bridge.Addon(root));File.WriteAllText(Path.Combine(Bridge.Addon(root),"cbreturn-owned.txt"),Bridge.Folder+" draft lifecycle fixture");
            string file=Path.Combine(Bridge.Addon(root),"Initial.lua"),id=Guid.NewGuid().ToString("N");
            var draft=new GameDraft("123456","en",id);var compose=new ComposeStatus {Id=id,State="ready",Language="en",Input="123456",Message="ready",DraftRevision=draft.Id};
            long gameNow=Bridge.UnixMilliseconds(DateTime.UtcNow.AddHours(8));
            Bridge.Publish(root,new Row[0],true,true,draft:draft,compose:compose,assistantConnected:true,gameClockConfirmed:true,gamePublishedAtMs:gameNow);
            string payload=File.ReadAllText(file);long gameDeadline=Int64.Parse(Regex.Match(payload,@"draftGameExpiresAtMs=(\d+)").Groups[1].Value,CultureInfo.InvariantCulture);
            Check(payload.Contains("draftRevision=\""+draft.Id+"\"")&&payload.Contains("composeDraftRevision=\""+draft.Id+"\"")&&gameDeadline>gameNow,"ready exact game draft lost its association/deadline");
            foreach(string state in new[]{"queued","processing","complete","failed","cancelled"}) {
                compose.State=state;Bridge.Publish(root,new Row[0],true,true,draft:draft,compose:compose);payload=File.ReadAllText(file);
                Check(payload.Contains("composeState=\""+state+"\"")&&!payload.Contains("draftRevision=")&&!payload.Contains("draftGbk=")&&!payload.Contains("composeDraftRevision="),"a "+state+" compose still published a fillable old game draft");
            }
            compose.State="ready";Bridge.Publish(root,new Row[0],true,true,draft:draft);Check(!File.ReadAllText(file).Contains("draftRevision="),"game draft without its compose became a standalone draft");
            compose.Id=Guid.NewGuid().ToString("N");Bridge.Publish(root,new Row[0],true,true,draft:draft,compose:compose);Check(!File.ReadAllText(file).Contains("draftRevision="),"old A draft associated with a newer B request");compose.Id=id;
            compose.DraftRevision=Guid.NewGuid().ToString("N");Bridge.Publish(root,new Row[0],true,true,draft:draft,compose:compose);Check(!File.ReadAllText(file).Contains("draftRevision="),"mismatched draft ID retained old game text");compose.DraftRevision=draft.Id;
            compose.Language="ru";Bridge.Publish(root,new Row[0],true,true,draft:draft,compose:compose);Check(!File.ReadAllText(file).Contains("draftRevision="),"mismatched language retained a game draft");compose.Language="en";
            Bridge.Publish(root,new Row[0],true,true,draft:draft,compose:compose,assistantConnected:true,gameClockConfirmed:true,gamePublishedAtMs:gameNow+5000);payload=File.ReadAllText(file);
            Check(payload.Contains("draftRevision=\""+draft.Id+"\"")&&payload.Contains("draftExpiresAtMs="+Bridge.UnixMilliseconds(draft.ExpiresUtc).ToString(CultureInfo.InvariantCulture))&&payload.Contains("draftGameExpiresAtMs="+gameDeadline.ToString(CultureInfo.InvariantCulture)),"republishing or association checks renewed a draft ID/deadline");
            var manual=new GameDraft("Independent manual draft","en");compose.State="cancelled";compose.DraftRevision=manual.Id;
            Bridge.Publish(root,new Row[0],true,true,draft:manual,compose:compose);payload=File.ReadAllText(file);
            Check(payload.Contains("draftRevision=\""+manual.Id+"\"")&&!payload.Contains("composeDraftRevision="),"stale cancelled compose suppressed or adopted an independent manual draft");
            Bridge.Publish(root,new Row[0],false,true,draft:manual,compose:compose);Check(!File.ReadAllText(file).Contains("draftRevision="),"paused independent draft escaped capture protection");
            bool invalid=false;try {new GameDraft("123","en","not-a-compose-id");}catch(IOException) {invalid=true;}Check(invalid,"invalid game compose origin was accepted");
            Console.WriteLine("PASS: cancelled/terminal/missing/mismatched compose A drafts are omitted, exact ready ID/language association only, independent manual drafts remain fillable without association, pause and original GUID/UTC/game deadlines preserved");
        } finally {if(Directory.Exists(root))Directory.Delete(root,true);}
    }
    static void ClockSerializationFixture(string root,string file) {
        Bridge.Publish(root,new Row[0],true,true);string payload=File.ReadAllText(file);
        Check(payload.Contains("gameClockConfirmed=false,gamePublishedAtMs=0,gameHeartbeatAtMs=0"),"legacy/default publication invented game-clock confirmation");
        long ahead=Bridge.UnixMilliseconds(DateTime.UtcNow.AddHours(8));
        Bridge.Publish(root,new Row[0],true,true,assistantConnected:true,gameClockConfirmed:true,gamePublishedAtMs:ahead,gameHeartbeatAtMs:ahead-500);payload=File.ReadAllText(file);
        Check(payload.Contains("gameClockConfirmed=true,gamePublishedAtMs="+ahead.ToString(CultureInfo.InvariantCulture)),"same-game clock with an eight-hour offset was treated as invalid UTC");
        Check(payload.Contains("gameHeartbeatAtMs="+(ahead-500).ToString(CultureInfo.InvariantCulture)),"heartbeat echo changed the original timestamp");
        foreach(long bad in new[]{-1L,ahead+1,1L}) {
            bool confirmed=bad!=1;bool rejected=false;
            try {Bridge.Publish(root,new Row[0],true,true,assistantConnected:true,gameClockConfirmed:confirmed,gamePublishedAtMs:confirmed?ahead:0,gameHeartbeatAtMs:bad);}
            catch(IOException) {rejected=true;}
            Check(rejected&&File.ReadAllText(file)==payload,"negative, future or unconfirmed heartbeat replaced a valid publication");
        }
        Bridge.Publish(root,new Row[0],true,true,assistantConnected:true,gameClockConfirmed:true,gamePublishedAtMs:ChatObjects.MaximumSafeInteger);payload=File.ReadAllText(file);
        Check(payload.Contains("gameClockConfirmed=true,gamePublishedAtMs="+ChatObjects.MaximumSafeInteger.ToString(CultureInfo.InvariantCulture)),"maximum safe game-clock integer was altered");
        foreach(long bad in new[]{-1L,0L,ChatObjects.MaximumSafeInteger+1}) {
            bool rejected=false;try {Bridge.Publish(root,new Row[0],true,true,assistantConnected:true,gameClockConfirmed:true,gamePublishedAtMs:bad);}catch(IOException) {rejected=true;}
            Check(rejected&&File.ReadAllText(file)==payload,"invalid confirmed clock replaced the prior valid publication");
        }
        foreach(bool capture in new[]{false,true}) {
            bool rejected=false;try {Bridge.Publish(root,new Row[0],capture,true,assistantConnected:!capture,gameClockConfirmed:true,gamePublishedAtMs:ahead);}catch(IOException) {rejected=true;}
            Check(rejected&&File.ReadAllText(file)==payload,"disabled or unacknowledged clock replaced the prior valid publication");
        }
        foreach(long bad in new[]{-1L,1L,ChatObjects.MaximumSafeInteger+1}) {
            bool rejected=false;try {Bridge.Publish(root,new Row[0],true,true,assistantConnected:true,gameClockConfirmed:false,gamePublishedAtMs:bad);}catch(IOException) {rejected=true;}
            Check(rejected&&File.ReadAllText(file)==payload,"unconfirmed nonzero/unsafe clock replaced the prior valid publication");
        }
        Console.WriteLine("PASS: game-clock serialization defaults false/zero; independent safe same-game clock accepted only with enabled acknowledged capture; invalid clock states preserve the prior file");
    }
    public static void Run() {
        string root=Path.Combine(Path.GetTempPath(),"lb-history-"+Guid.NewGuid().ToString("N"));
        try {
            Directory.CreateDirectory(Bridge.Addon(root));File.WriteAllText(Path.Combine(Bridge.Addon(root),"cbreturn-owned.txt"),Bridge.Folder+" history fixture");
            string file=Path.Combine(Bridge.Addon(root),"Initial.lua");
            var legacy=new StringBuilder("Global(\"CBReturnData\",{revision=\"legacy094\",rows={\n");
            for(int i=Bridge.MaximumHistoryRows+2;i>=1;i--)legacy.Append(Line("player"+i,100+i));legacy.Append("}})\n");File.WriteAllText(file,legacy.ToString());
            var rows=Bridge.ReadRows(root);Check(rows.Count==Bridge.MaximumHistoryRows&&rows[0].who=="player3"&&rows[rows.Count-1].who=="player"+(Bridge.MaximumHistoryRows+2),"legacy newest-first history was not normalized to the latest bounded records in chat order");
            Check(rows[0].capturedAtMs==0&&rows[rows.Count-1].capturedAtMs==0,"legacy history acquired a fake timestamp");
            Check(rows[0].id=="legacy-legacy094-"+Bridge.MaximumHistoryRows&&rows[rows.Count-1].id=="legacy-legacy094-1"&&rows[0].order==1&&rows[rows.Count-1].order==Bridge.MaximumHistoryRows,"legacy ids or normalized orders do not match Lua migration");
            string firstId=rows[0].id;rows[0].order=1234567890123L;rows[7].order=9000000000000000L;rows[0].capturedAtMs=1796083200123L;rows[7].capturedAtMs=ChatObjects.MaximumSafeInteger;rows[0].channel=-10004;rows[1].channel=-10006;
            var observed=new List<int>();for(int channel=70;channel>=0;channel--)observed.Add(channel);observed.AddRange(new[]{-10003,-10004,-10005,-10006});observed.Add(1000000000);
            Bridge.Publish(root,rows,true,true,3,22,0,null,null,null,observed,new List<int>{3021,3021,-10003,-10006,1000000000},42);string published=File.ReadAllText(file);Check(published.Contains("rowOrder=\"oldest-first\"")&&published.Contains("id=\""+firstId+"\""),"publication has no explicit chat order or stable id");
            Match observedMatch=Regex.Match(published,@"observedChannels=\{(?<items>[^}]*)\}");Match hiddenMatch=Regex.Match(published,@"hiddenChannels=\{(?<items>[^}]*)\}");var expectedChannels=new List<string>{"-10006","-10005","-10004","-10003"};for(int channel=0;channel<60;channel++)expectedChannels.Add(channel.ToString(CultureInfo.InvariantCulture));
            Check(observedMatch.Success&&observedMatch.Groups["items"].Value==String.Join(",",expectedChannels)+","&&hiddenMatch.Success&&hiddenMatch.Groups["items"].Value=="", "published observations were not bounded or legacy hidden channels were retained");
            Check(published.Contains("channelRevision=42"),"publication lost independent channel revision");
            var restored=Bridge.ReadRows(root);Check(restored.Count==Bridge.MaximumHistoryRows,"roundtrip lost history");
            for(int i=0;i<rows.Count;i++)Check(restored[i].id==rows[i].id&&restored[i].order==rows[i].order&&restored[i].who==rows[i].who&&restored[i].channel==rows[i].channel&&restored[i].original==rows[i].original&&restored[i].chinese==rows[i].chinese&&restored[i].capturedAtMs==rows[i].capturedAtMs,"roundtrip changed a history field");
            Bridge.Publish(root,restored,false,true);var republished=Bridge.ReadRows(root);Check(republished[0].id==firstId&&republished[0].order==1234567890123L&&republished[0].capturedAtMs==1796083200123L&&republished[7].capturedAtMs==ChatObjects.MaximumSafeInteger,"republish/restart changed a stable message id, order or captured time");
            var repeated=new List<Row>();for(int i=0;i<Bridge.MaximumHistoryRows+2;i++)repeated.Add(new Row{who="same",original="repeat",chinese="重复",channel=-22,order=200+i});
            repeated[6].id="bad\"}); error('INJECTED'); --";repeated[6].order=-9;repeated[7].order=9000000000000001L;
            Bridge.Publish(root,repeated,true,true);var recent=Bridge.ReadRows(root);Check(recent.Count==Bridge.MaximumHistoryRows&&recent[0].order==202&&recent[recent.Count-1].order==201+Bridge.MaximumHistoryRows,"publisher failed to retain newest bounded records in ascending input order");
            var ids=new HashSet<string>();foreach(var row in recent)Check(ids.Add(row.id)&&Regex.IsMatch(row.id,@"\A[A-Za-z0-9_-]{1,96}\z")&&row.channel==-22&&row.order>0&&row.order<=9000000000000000L,"same-text messages share an id, unsafe id escaped, or order/channel invalid");
            Check(!File.ReadAllText(file).Contains("INJECTED"),"unsafe id became generated Lua");
            var maximumRows=new List<Row>();string maximumItem="【物品：最大装备】";var maximumObjects=new List<ChatObjectSpan>();var maximumObjectText=new StringBuilder();
            for(int i=0;i<32;i++) {maximumObjects.Add(new ChatObjectSpan{Start=maximumObjectText.Length,Length=maximumItem.Length,Color="FFFF8000",ItemId=ChatObjects.MaximumSafeInteger-i,CapturedWorldMs=ChatObjects.MaximumSafeInteger,CapturedPlayMs=ChatObjects.MaximumSafeInteger,HasInteractionMetadata=true});maximumObjectText.Append(maximumItem);}
            string maximumOriginal=maximumObjectText+new String('中',1500-maximumObjectText.Length),maximumChinese=maximumObjectText+new String('中',2500-maximumObjectText.Length),maximumMetadata=ChatObjects.Encode(maximumOriginal,maximumObjects);
            Check(maximumMetadata.Length>1024&&maximumMetadata.Length<=ChatObjects.MaximumMetadataLength,"maximum item identities were not included in history sizing fixture");
            for(int i=0;i<Bridge.MaximumHistoryRows;i++)maximumRows.Add(new Row{who=new String('中',120),original=maximumOriginal,chinese=maximumChinese,objects=maximumMetadata,translatedObjects=maximumMetadata,capturedAtMs=ChatObjects.MaximumSafeInteger,channel=77,order=300+i});
            Bridge.Publish(root,maximumRows,true,true);string maximumPayload=File.ReadAllText(file);
            var maximumRestored=Bridge.ReadRows(root);
            Check(new FileInfo(file).Length<=200000&&maximumRows.Count==Bridge.MaximumHistoryRows&&maximumRestored.Count>0&&maximumRestored.Count<Bridge.MaximumHistoryRows,"large history was not trimmed to complete newest records under 200 KB");
            Check(maximumRestored[0].original==maximumRows[0].original&&maximumRestored[maximumRestored.Count-1].chinese==maximumRows[maximumRows.Count-1].chinese&&maximumRestored[maximumRestored.Count-1].order==maximumRows[maximumRows.Count-1].order,"byte-budget trimming truncated a field or discarded the latest record");
            foreach(var row in maximumRestored) {var sourceObjects=ChatObjects.Read(row.original,row.objects);var translatedObjects=ChatObjects.Read(row.chinese,row.translatedObjects);Check(sourceObjects.Count==32&&translatedObjects.Count==32&&row.objects==maximumMetadata&&row.translatedObjects==maximumMetadata,"maximum object metadata was truncated in byte-bounded history");for(int i=0;i<32;i++)Check(sourceObjects[i].ItemId==ChatObjects.MaximumSafeInteger-i&&translatedObjects[i].CapturedWorldMs==ChatObjects.MaximumSafeInteger&&translatedObjects[i].CapturedPlayMs==ChatObjects.MaximumSafeInteger,"byte-bounded history lost exact interaction integers");}
            string preservedPayload=maximumPayload;
            foreach(long badTime in new[]{-1L,ChatObjects.MaximumSafeInteger+1}) {bool timeRejected=false;try {Bridge.Publish(root,new[]{new Row{who="same",original="repeat",chinese="重复",capturedAtMs=badTime}},true,true);}catch(IOException) {timeRejected=true;}Check(timeRejected&&File.ReadAllText(file)==preservedPayload,"invalid capture time replaced valid history");}
            var oversizedRows=new List<Row>();for(int i=0;i<Bridge.MaximumHistoryRows;i++)oversizedRows.Add(new Row{who="same",original="repeat",chinese=new String('中',25000),channel=77,order=400+i});
            bool oversizedRejected=false;try {Bridge.Publish(root,oversizedRows,true,true);}catch(IOException) {oversizedRejected=true;}
            Check(oversizedRejected&&File.ReadAllText(file)==preservedPayload,"oversized output was not rejected before replacing valid player history");
            var aggregateRows=new List<Row>();for(int i=0;i<Bridge.MaximumHistoryRows;i++)aggregateRows.Add(new Row{who=new String('中',4000),original=new String('中',4000),chinese=new String('中',4000),channel=77,order=500+i});
            var retainedAggregate=new List<Row>();Bridge.Publish(root,aggregateRows,true,true,retainedRows:retainedAggregate);
            var aggregateSaved=Bridge.ReadRows(root);Check(new FileInfo(file).Length<=200000&&aggregateSaved.Count>0&&aggregateSaved.Count<aggregateRows.Count&&retainedAggregate.Count==aggregateSaved.Count&&aggregateSaved[aggregateSaved.Count-1].order==aggregateRows[aggregateRows.Count-1].order,"aggregate byte-budget trimming lost the latest complete record or did not report retained rows");
            for(int i=0;i<aggregateSaved.Count;i++)Check(aggregateSaved[i].original.Length==4000&&aggregateSaved[i].chinese.Length==4000&&aggregateSaved[i].id==retainedAggregate[i].id,"aggregate trimming cut text or retained-row identity");
            preservedPayload=File.ReadAllText(file);
            var mixedTraffic=new List<Row>{new Row{who="player",original="keep this player",chinese="保留玩家消息",channel=77,order=1}};
            for(int i=0;i<200;i++)mixedTraffic.Add(new Row{who="system",original="routine "+i,chinese="routine "+i,channel=i%2==0?-10101:-10102,order=2+i});
            for(int i=0;i<200;i++)mixedTraffic.Add(new Row{who="battle",original="combat "+i,chinese="combat "+i,channel=i%2==0?-10200:-10201,order=202+i});
            var capped=Bridge.RetainHistory(mixedTraffic);Check(capped.Count==1+Bridge.MaximumRoutineHistoryRows+Bridge.MaximumCombatHistoryRows&&capped[0].original=="keep this player"&&capped[capped.Count-1].original=="combat 199","hidden routine/combat traffic replaced the player conversation or evicted the latest combat record");
            Bridge.Publish(root,mixedTraffic,true,true);var mixedSaved=Bridge.ReadRows(root);
            Check(mixedSaved.Count==capped.Count&&mixedSaved[0].original=="keep this player"&&mixedSaved.FindAll(delegate(Row row) {return row.channel==-10101||row.channel==-10102;}).Count==Bridge.MaximumRoutineHistoryRows&&mixedSaved.FindAll(delegate(Row row) {return CaptureProtocol.IsCombatChannel(row.channel);}).Count==Bridge.MaximumCombatHistoryRows,"published/reloaded high-volume retention differs from the shared history policy");
            for(int i=1;i<mixedSaved.Count;i++)Check(mixedSaved[i-1].order<mixedSaved[i].order,"category retention reordered the unified timeline");
            preservedPayload=File.ReadAllText(file);
            var oversizedField=new List<Row>{new Row{who="ok",original="small",chinese=new String('中',8001),channel=77,order=600}};
            bool fieldRejected=false;try {Bridge.Publish(root,oversizedField,true,true);}catch(IOException) {fieldRejected=true;}
            Check(fieldRejected&&File.ReadAllText(file)==preservedPayload,"an individually oversized hex field passed the Unhex boundary or replaced valid history");
            File.WriteAllText(file,"Global(\"CBReturnData\",{rows={"+Line("older")+"}})");var missing=Bridge.ReadRows(root);Check(missing.Count==1&&missing[0].id=="legacy-empty-1"&&missing[0].order==1,"missing legacy revision/order fallback differs");
            File.WriteAllText(file,"Global(\"CBReturnData\",{revision=\"order094\",rowOrder=\"oldest-first\",rows={"+Line("older",1,",id=\"safe_id\",order=7")+Line("newer",2)+"}})");var mixed=Bridge.ReadRows(root);Check(mixed.Count==2&&mixed[0].who=="older"&&mixed[0].id=="safe_id"&&mixed[0].order==7&&mixed[1].who=="newer"&&mixed[1].order==2,"optional id/order or explicit oldest-first parsing failed");
            foreach(string badTime in new[]{"-1","01","1.5","1e3","9007199254740992"}) {File.WriteAllText(file,"Global(\"CBReturnData\",{rows={"+Line("time",1,",id=\"time_id\",order=1,capturedAtMs="+badTime)+"}})");var invalidTime=Bridge.ReadRows(root);Check(invalidTime.Count==1&&invalidTime[0].capturedAtMs==0&&invalidTime[0].original=="same original","invalid persisted time removed text or fabricated a fallback");}
            var defaults=new JavaScriptSerializer().Deserialize<UiPreferences>("{}");var legacyReading=new JavaScriptSerializer().Deserialize<UiPreferences>("{\"ReadingFontSize\":18,\"NpcOnly\":true}");var toggles=new JavaScriptSerializer().Deserialize<UiPreferences>("{\"ShowTimestamp\":true,\"ShowChannel\":false,\"ShowNickname\":false}");
            Check(!defaults.ShowTimestamp&&defaults.ShowChannel&&defaults.ShowNickname&&defaults.ReadingFontSize==22&&!legacyReading.ShowTimestamp&&legacyReading.ShowChannel&&Bridge.NormalizeGameFontSize(legacyReading.ReadingFontSize)==18,"reading preference defaults or legacy 18px migration changed");
            string toggleJson=new JavaScriptSerializer().Serialize(toggles);var savedToggles=new JavaScriptSerializer().Deserialize<UiPreferences>(toggleJson);Check(savedToggles.ShowTimestamp&&!savedToggles.ShowChannel&&!savedToggles.ShowNickname,"reading toggles did not survive preference serialization");
            for(int size=14;size<=30;size+=2) {Bridge.Publish(root,new Row[0],false,true,gameFontSize:size,showTimestamp:true,showChannel:false,showNickname:false);string reading=File.ReadAllText(file);Check(reading.Contains("settings={fontSize="+size+",showTimestamp=true,showChannel=false,showNickname=false"),"valid 14..30 even font or independent reading toggles were normalized away");}
            Bridge.Publish(root,new Row[0],false,true);Check(File.ReadAllText(file).Contains("settings={fontSize=22,showTimestamp=false,showChannel=true,showNickname=true"),"default reading publication changed");
            NativeStyleHistoryFixture(root,file);ClockSerializationFixture(root,file);PublicationResilienceFixture(root,file);
            Console.WriteLine("PASS: captured event times survive publish/restart without fake legacy timestamps; reading toggle defaults/preferences and 14..30 fonts preserved");
            Console.WriteLine("PASS: old newest-first migration, oldest-first bounded 80-record retention, stable unique row ids, unsafe id rejection, 0..9e15 order metadata, routine/combat retention caps and complete-record 200 KB budgeting, exact 16-digit item identities and safe invalid-field rejection, complete history roundtrip and republish; isolated fixture only");
        } finally {
            string full=Path.GetFullPath(root),temp=Path.GetFullPath(Path.GetTempPath());if(full.StartsWith(temp,StringComparison.OrdinalIgnoreCase)&&Path.GetFileName(full).StartsWith("lb-history-",StringComparison.Ordinal)&&Directory.Exists(full))Directory.Delete(full,true);
        }
    }
}
}
