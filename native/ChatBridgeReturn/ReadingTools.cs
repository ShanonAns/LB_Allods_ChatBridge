using System;
using System.Collections.Generic;
using System.Drawing;
using System.IO;
using System.Text;
using System.Text.RegularExpressions;
using System.Web.Script.Serialization;
using System.Windows.Forms;

namespace ChatBridgeReturn {
// The log carries only a bounded selection reference, never copied chat text.
// Resolve it against this helper's current retained rows on the UI thread.
public sealed class ReaderClipboardStatus {
    public string Session=Guid.NewGuid().ToString("N"),Id,State;
    public long GamePublishedAtMs;
}
public sealed class ReaderClipboardRequest {
    static readonly Regex Wire=new Regex(@"CBRETURN\|CLIPBOARD\|(?<id>[a-f0-9]{32})\|(?<session>[a-f0-9]{32})\|(?<revision>[A-Za-z0-9_-]{1,80})\|(?<row>[A-Za-z0-9_-]{1,100})\|(?<mode>original|translation|both|name)\|(?<time>[0-9]{1,16})[ \t\r]*$",RegexOptions.Compiled);
    public string Id,Session,Revision,RowId,Mode;public long GameTimeMs;
    public static bool TryRead(string line,out ReaderClipboardRequest request) {
        request=null;if(line==null||line.Length>700)return false;var match=Wire.Match(line);long time;
        if(!match.Success||!Bridge.TryCapturedAt(match.Groups["time"].Value,out time)||time<=0)return false;
        request=new ReaderClipboardRequest {Id=match.Groups["id"].Value,Session=match.Groups["session"].Value,Revision=match.Groups["revision"].Value,RowId=match.Groups["row"].Value,Mode=match.Groups["mode"].Value,GameTimeMs=time};return true;
    }
}
// Favorites are explicit user selections; ordinary reception does not create a
// second unbounded chat archive. Persist only display data, never live object IDs.
public sealed class ReaderFavorite {
    public string Id,Who,Original,Translation,Session,Direction,Recipient,Shard;
    public int Channel;public long CapturedAtMs;
    public static ReaderFavorite From(Row row) {
        return new ReaderFavorite {Id=row.id,Who=row.who,Original=row.original,Translation=row.chinese,Session=row.session,Direction=row.direction,Recipient=row.recipient,Shard=row.shard,Channel=row.channel,CapturedAtMs=row.capturedAtMs};
    }
    public Row ToRow() {return new Row {id=Id,who=Who,original=Original,chinese=Translation,session=Session,direction=Direction,recipient=Recipient,shard=Shard,channel=Channel,capturedAtMs=CapturedAtMs,translationState="original"};}
}
public static class ReaderLibrary {
    public const int MaximumFavorites=100,MaximumBytes=262144;
    static bool Text(string value,int limit) {return value==null||value.Length<=limit&&value.IndexOf('\0')<0;}
    public static List<ReaderFavorite> Validate(IEnumerable<ReaderFavorite> source) {
        var result=new List<ReaderFavorite>();var ids=new HashSet<string>(StringComparer.Ordinal);
        if(source==null)throw new IOException("收藏文件没有有效的记录列表。");
        foreach(var item in source) {
            if(item==null||String.IsNullOrEmpty(item.Id)||!Regex.IsMatch(item.Id,@"\A[A-Za-z0-9_-]{1,100}\z")||!ids.Add(item.Id)||!Text(item.Who,240)||!Text(item.Recipient,240)||!Text(item.Shard,240)||!Text(item.Session,256)||!Text(item.Original,6000)||!Text(item.Translation,6000)||String.IsNullOrWhiteSpace(item.Original)||item.CapturedAtMs<0||item.CapturedAtMs>ChatObjects.MaximumSafeInteger)throw new IOException("收藏文件含无效、重复或过长的记录，原文件保留。");
            if(item.Direction!=null&&item.Direction!="in"&&item.Direction!="out"&&item.Direction!="none")throw new IOException("收藏的消息方向无效。");
            result.Add(item);if(result.Count>MaximumFavorites)throw new IOException("最多保留 100 条收藏，请先移除一些记录。");
        }return result;
    }
    public static List<ReaderFavorite> Load(string path) {
        if(path==null||!File.Exists(path))return new List<ReaderFavorite>();Bridge.Plain(Path.GetDirectoryName(path));
        if((File.GetAttributes(path)&FileAttributes.ReparsePoint)!=0||new FileInfo(path).Length>MaximumBytes)throw new IOException("收藏文件异常或超过 256 KB，原文件保留。");
        try {return Validate(new JavaScriptSerializer {MaxJsonLength=MaximumBytes}.Deserialize<List<ReaderFavorite>>(File.ReadAllText(path,Encoding.UTF8)));}
        catch(IOException) {throw;}catch {throw new IOException("收藏文件无法读取，原文件保留；请检查后再操作。");}
    }
    public static void Save(string path,IEnumerable<ReaderFavorite> source) {
        var data=Validate(source);string json=new JavaScriptSerializer {MaxJsonLength=8388608}.Serialize(data);
        if(Encoding.UTF8.GetByteCount(json)>MaximumBytes)throw new IOException("收藏总内容超过 256 KB，请减少记录后重试。");
        if(path==null)return;Bridge.Plain(Path.GetDirectoryName(path));Directory.CreateDirectory(Path.GetDirectoryName(path));Bridge.Atomic(path,json);
    }
    public static bool Matches(Row row,string query,int? channel,string person) {
        if(channel.HasValue&&row.channel!=channel.Value)return false;
        if(!String.IsNullOrWhiteSpace(person)&&((row.who??"").IndexOf(person,StringComparison.OrdinalIgnoreCase)<0&&(row.recipient??"").IndexOf(person,StringComparison.OrdinalIgnoreCase)<0))return false;
        if(String.IsNullOrWhiteSpace(query))return true;
        return ((row.original??"")+"\n"+(row.chinese??"")+"\n"+(row.who??"")+"\n"+(row.recipient??"")+"\n"+(row.shard??"")).IndexOf(query,StringComparison.OrdinalIgnoreCase)>=0;
    }
    public static string DisplayTime(long value) {try {return value>0?new DateTime(1970,1,1,0,0,0,DateTimeKind.Utc).AddMilliseconds(value).ToLocalTime().ToString("MM-dd HH:mm:ss"):"时间未知";}catch(ArgumentOutOfRangeException) {return "时间未知";}}
    public static string CopyText(Row row,int mode) {
        if(row==null)return "";if(mode==3)return row.who??"";if(mode==0)return row.original??"";if(mode==1)return String.IsNullOrWhiteSpace(row.chinese)?row.original??"":row.chinese;
        string original=row.original??"",translated=row.chinese??"";return original+(String.IsNullOrWhiteSpace(translated)||translated==original?"":Environment.NewLine+translated);
    }
}
public static class ReaderLibraryTests {
    static void Check(bool value,string message) {if(!value)throw new InvalidOperationException(message);}
    public static void Run() {
        string directory=Path.Combine(Path.GetTempPath(),"lb-reader-tests-"+Guid.NewGuid().ToString("N"));Directory.CreateDirectory(directory);string path=Path.Combine(directory,"favorites.json");
        try {
            var row=new Row {id="msg-fixture",who="Alice",recipient="Bob",shard="Server",session="game-123",original="Привет, traveler",chinese="你好，旅行者",channel=17,capturedAtMs=1796170000000L,objects="PRIVATE_LIVE_OBJECT_METADATA",direction="in"};
            Check(ReaderLibrary.Matches(row,"TRAVELER",17,"bob")&&!ReaderLibrary.Matches(row,"travel",18,"bob")&&!ReaderLibrary.Matches(row,"travel",17,"other"),"Reader filtering lost exact channel, participant, or case-insensitive query");
            Check(ReaderLibrary.CopyText(row,0)==row.original&&ReaderLibrary.CopyText(row,1)==row.chinese&&ReaderLibrary.CopyText(row,2)==row.original+Environment.NewLine+row.chinese,"Reader copy modes changed text");row.chinese=row.original;Check(ReaderLibrary.CopyText(row,2)==row.original,"Bilingual copy duplicated original-only message");
            row.direction="out";row.who="Self sender";row.recipient="";Check(ReaderLibrary.CopyText(row,3)=="Self sender","Outgoing name copy used an empty recipient");row.recipient="Other player";Check(ReaderLibrary.CopyText(row,3)=="Self sender","Outgoing private name copy used its recipient");
            ReaderClipboardRequest request;string copyWire="CBRETURN|CLIPBOARD|"+new string('a',32)+"|"+new string('b',32)+"|fixture_rev|msg-fixture|original|1796170000000";
            Check(ReaderClipboardRequest.TryRead(copyWire,out request)&&request.RowId=="msg-fixture"&&request.Mode=="original","Clipboard reference request did not parse");
            foreach(string invalid in new[]{copyWire+"|PRIVATE CHAT",copyWire.Replace("|original|","|send|"),copyWire.Replace("|msg-fixture|","|../private|"),copyWire.Replace("1796170000000","9007199254740992"),copyWire.Replace("1796170000000","0"),copyWire.Replace(new string('b',32),"old_session")})Check(!ReaderClipboardRequest.TryRead(invalid,out request),"Malformed clipboard reference accepted");
            row.direction="in";row.who="Alice";row.recipient="Bob";
            Check(ReaderLibrary.DisplayTime(ChatObjects.MaximumSafeInteger)=="时间未知","Unrepresentable historical date crashed display");
            var favorites=new List<ReaderFavorite> {ReaderFavorite.From(row)};ReaderLibrary.Save(path,favorites);var loaded=ReaderLibrary.Load(path);Check(loaded.Count==1&&loaded[0].ToRow().original==row.original&&loaded[0].Direction=="in"&&!File.ReadAllText(path).Contains("PRIVATE_LIVE_OBJECT_METADATA"),"Favorites lost fields or persisted live object identity");
            for(int i=1;i<ReaderLibrary.MaximumFavorites;i++) {var copy=row.Clone();copy.id="favorite-"+i;favorites.Add(ReaderFavorite.From(copy));}ReaderLibrary.Save(path,favorites);string before=File.ReadAllText(path);favorites.Add(ReaderFavorite.From(new Row {id="overflow",original="one too many"}));bool rejected=false;try {ReaderLibrary.Save(path,favorites);}catch(IOException){rejected=true;}Check(rejected&&File.ReadAllText(path)==before,"Favorite cap replaced valid file");
            rejected=false;try {ReaderLibrary.Save(path,new[]{new ReaderFavorite {Id="duplicate",Original="first"},new ReaderFavorite {Id="duplicate",Original="second"}});}catch(IOException){rejected=true;}Check(rejected&&File.ReadAllText(path)==before,"Duplicate favorites replaced valid file");
            var huge=new List<ReaderFavorite>();for(int i=0;i<90;i++)huge.Add(new ReaderFavorite {Id="huge-"+i,Original=new string('中',6000)});rejected=false;try {ReaderLibrary.Save(path,huge);}catch(IOException){rejected=true;}Check(rejected&&File.ReadAllText(path)==before,"Favorite byte budget bypassed or changed old file");
            File.WriteAllText(path,"not JSON");rejected=false;try {ReaderLibrary.Load(path);}catch(IOException){rejected=true;}Check(rejected&&File.ReadAllText(path)=="not JSON","Malformed favorite file was silently overwritten");
            Console.WriteLine("PASS: bounded explicit favorites, atomic preserve-on-error, no live object IDs, original/translation/bilingual copy, person/channel/text filtering and safe history dates; synthetic offline data");
        }finally {if(Directory.Exists(directory))Directory.Delete(directory,true);}
    }
}
public sealed partial class App {
    ReaderClipboardStatus readerClipboard=new ReaderClipboardStatus();string readerClipboardRoot;
    bool readerClipboardPublishPending;Action<string> readerClipboardWrite;
    long readerClipboardGameTime;DateTime readerClipboardHeartbeatUtc=DateTime.MinValue,readerClipboardClockPublishedUtc=DateTime.MinValue;int readerClipboardEpoch=-1;
    readonly HashSet<string> readerClipboardSeen=new HashSet<string>(StringComparer.Ordinal);readonly Queue<string> readerClipboardSeenOrder=new Queue<string>();
    void EnsureReaderClipboardRoot(string root) {
        if(String.Equals(root,readerClipboardRoot,StringComparison.OrdinalIgnoreCase))return;
        readerClipboardRoot=root;readerClipboard=new ReaderClipboardStatus();ResetReaderClipboardHeartbeat();readerClipboardPublishPending=false;readerClipboardSeen.Clear();readerClipboardSeenOrder.Clear();
    }
    void ResetReaderClipboardHeartbeat() {readerClipboardGameTime=0;readerClipboardHeartbeatUtc=readerClipboardClockPublishedUtc=DateTime.MinValue;readerClipboardEpoch=-1;readerClipboard.GamePublishedAtMs=0;}
    void UpdateReaderClipboardClock(DateTime now) {
        double age=(now-readerClipboardHeartbeatUtc).TotalMilliseconds;
        readerClipboard.GamePublishedAtMs=readerClipboardEpoch==captureEpoch&&readerClipboardGameTime>0&&age>=0&&age<=35000&&readerClipboardGameTime<=ChatObjects.MaximumSafeInteger-(long)age?readerClipboardGameTime+(long)age:0;
    }
    void ObserveReaderClipboardHeartbeat(string line,DateTime receivedUtc) {
        var match=Regex.Match(line,@"CBRETURN\|HEARTBEAT\|([A-Za-z0-9_-]{1,80})\|[01]\|([0-9]{1,16})[ \t\r]*$");long time;
        if(closing||currentRoot==null||!String.Equals(readerClipboardRoot,currentRoot,StringComparison.OrdinalIgnoreCase)||!match.Success||!IsActiveRevision(match.Groups[1].Value)||!Bridge.TryCapturedAt(match.Groups[2].Value,out time)||time<=0)return;
        readerClipboardGameTime=time;readerClipboardHeartbeatUtc=receivedUtc;readerClipboardEpoch=captureEpoch;
        if((receivedUtc-readerClipboardClockPublishedUtc).TotalSeconds>=10)readerClipboardPublishPending=true;
    }
    void PublishReaderClipboardReceipt() {
        if(!readerClipboardPublishPending||currentRoot==null||closing||!String.Equals(readerClipboardRoot,currentRoot,StringComparison.OrdinalIgnoreCase))return;
        try {RecordRevision(PublishRows(currentRoot,rows,capture.Checked),false);readerClipboardPublishPending=false;}
        catch(IOException) {}catch(UnauthorizedAccessException) {}
    }
    void ObserveReaderClipboard(string line) {
        ReaderClipboardRequest request;DateTime now=DateTime.UtcNow;
        if(closing||currentRoot==null||!ReaderClipboardRequest.TryRead(line,out request)||!String.Equals(readerClipboardRoot,currentRoot,StringComparison.OrdinalIgnoreCase)||request.Session!=readerClipboard.Session||!IsActiveRevision(request.Revision)||readerClipboardEpoch!=captureEpoch)return;
        double age=(now-readerClipboardHeartbeatUtc).TotalMilliseconds;
        if(age<0||age>35000||Math.Abs(request.GameTimeMs-(readerClipboardGameTime+age))>15000||!readerClipboardSeen.Add(request.Id))return;
        readerClipboardSeenOrder.Enqueue(request.Id);if(readerClipboardSeenOrder.Count>512)readerClipboardSeen.Remove(readerClipboardSeenOrder.Dequeue());
        Row selected=rows.Find(delegate(Row row){return row.id==request.RowId;});
        string value=ReaderLibrary.CopyText(selected,request.Mode=="original"?0:request.Mode=="translation"?1:request.Mode=="name"?3:2);
        string state="missing";
        if(!String.IsNullOrWhiteSpace(value)) {
            try {if(readerClipboardWrite==null)throw new InvalidOperationException("Clipboard writer is unavailable.");readerClipboardWrite(value);state="copied";}
            catch(System.Runtime.InteropServices.ExternalException) {state="failed";}
            catch(System.Threading.ThreadStateException) {state="failed";}
            catch(InvalidOperationException) {state="failed";}
        }
        readerClipboard.Id=request.Id;readerClipboard.State=state;readerClipboardPublishPending=true;PublishReaderClipboardReceipt();
    }
    ReaderOptions readerNotifications;int readerHistoryLimit=80;bool readerSoundWhisper,readerSoundKeywords;string readerFavoritesFile;
    readonly HashSet<string> readerNotified=new HashSet<string>(StringComparer.Ordinal);readonly Queue<string> readerNotifiedOrder=new Queue<string>();
    DateTime readerLastSoundUtc=DateTime.MinValue;Action readerSoundAction;
    void InitializeReaderTools(UiPreferences preferences,string local) {
        readerClipboardWrite=delegate(string value) {if(fixtureMode)throw new InvalidOperationException("Offline fixtures must inject a clipboard writer.");Clipboard.SetText(value);};
        readerNotifications=new ReaderOptions {social=preferences.NotifySocial,progress=preferences.NotifyProgress,partyLoot=preferences.NotifyPartyLoot};
        readerHistoryLimit=preferences.HistoryLimit==160||preferences.HistoryLimit==320?preferences.HistoryLimit:80;
        readerSoundWhisper=preferences.SoundWhisper;readerSoundKeywords=preferences.SoundKeywords;
        readerFavoritesFile=fixtureMode?null:Path.Combine(local,"reader-favorites.json");
        readerSoundAction=delegate {if(!fixtureMode)System.Media.SystemSounds.Asterisk.Play();};
    }
    void BuildReaderSettings(TabPage page) {
        if(page.Controls.Count==0)return;var host=page.Controls[0];var box=Expandable(host,"聊天记录与提醒");
        box.Controls.Add(Muted("接收即显示原文，译文在原位置补齐。额外通知只影响对应类别，不会改变玩家聊天采集。"));
        var countRow=new FlowLayoutPanel {AutoSize=true,Dock=DockStyle.Top,WrapContents=true};countRow.Controls.Add(Label("最近记录上限"));
        var count=new ComboBox {DropDownStyle=ComboBoxStyle.DropDownList,Width=140,AccessibleName="最近聊天记录保留条数"};count.Items.AddRange(new object[]{"80 条","160 条","320 条"});count.SelectedIndex=readerHistoryLimit==320?2:readerHistoryLimit==160?1:0;countRow.Controls.Add(count);box.Controls.Add(countRow);
        box.Controls.Add(Muted("仍受 200,000 字节文件预算及日常／战斗分类配额限制，实际条数可能更少。升级或重开不默认清空；失效旧物品只显示文字。"));
        var social=new CheckBox {Text="好友、公会、队伍状态通知",AutoSize=true,Checked=readerNotifications.social};
        var progress=new CheckBox {Text="任务目标、倒计时和声望进度",AutoSize=true,Checked=readerNotifications.progress};
        var party=new CheckBox {Text="队友拾取物品和钱币",AutoSize=true,Checked=readerNotifications.partyLoot};
        var whisper=new CheckBox {Text="新收到私聊时播放助手提示音",AutoSize=true,Checked=readerSoundWhisper};
        var keywords=new CheckBox {Text="匹配已保存重点词时播放助手提示音",AutoSize=true,Checked=readerSoundKeywords};
        foreach(var control in new[]{social,progress,party,whisper,keywords}) {control.Margin=new Padding(0,3,0,5);box.Controls.Add(control);}
        box.Controls.Add(Muted("助手提示音默认关闭，使用 Windows 声音设置；它与游戏静音独立。每条只提醒一次，全局至少间隔 15 秒，不在通知中展示聊天内容。"));
        EventHandler changed=delegate {if(initializing)return;readerHistoryLimit=count.SelectedIndex==2?320:count.SelectedIndex==1?160:80;readerNotifications.social=social.Checked;readerNotifications.progress=progress.Checked;readerNotifications.partyLoot=party.Checked;readerSoundWhisper=whisper.Checked;readerSoundKeywords=keywords.Checked;SavePreferences();PublishReading();};
        count.SelectedIndexChanged+=changed;foreach(var control in new[]{social,progress,party,whisper,keywords})control.CheckedChanged+=changed;
        var open=new SoftButton {Text="搜索、复制与收藏聊天记录",MinimumSize=new Size(220,38),AccessibleName="打开本机聊天记录工具"};open.Click+=delegate {ShowReaderHistory();};box.Controls.Add(open);
        box.Controls.Add(Muted("搜索只涵盖助手当前已保留的记录。收藏仅在主动点击时保存到本机，最多 100 条／256 KB，可单独移除；不会随插件或诊断导出。"));
    }
    void PreserveFailedOriginal(Row row) {
        if(row==null)return;var copy=row.Clone();copy.translationState="failed";copy.chinese=copy.original;copy.translatedObjects=copy.objects;
        var merged=Bridge.UpsertRows(rows,new[]{copy});rows.Clear();rows.AddRange(merged);
        if(currentRoot!=null&&!closing)try {RecordRevision(PublishRows(currentRoot,rows,capture.Checked),false);}catch(IOException) {queueStatusPublishPending=true;}catch(UnauthorizedAccessException) {queueStatusPublishPending=true;}
    }
    void MarkPendingReaderRows(string state) {MarkPendingReaderRows(rows,state);}
    static void MarkPendingReaderRows(IEnumerable<Row> values,string state) {foreach(var row in values)if(row.translationState=="pending")row.translationState=state;}
    bool ReaderKeywordMatch(string text) {
        if(!initialHighlightEnabled||String.IsNullOrWhiteSpace(text))return false;
        foreach(string word in GameGlossary.ParseHighlightKeywords(initialHighlightKeywords??"")) {
            int at=0;while((at=text.IndexOf(word,at,StringComparison.OrdinalIgnoreCase))>=0) {
                bool ascii=true;foreach(char c in word)if(c>127) {ascii=false;break;}
                if(!ascii||((at==0||!ReaderAsciiWord(text[at-1]))&&(at+word.Length==text.Length||!ReaderAsciiWord(text[at+word.Length]))))return true;at+=Math.Max(1,word.Length);
            }
        }return false;
    }
    static bool ReaderAsciiWord(char c) {return c>='a'&&c<='z'||c>='A'&&c<='Z'||c>='0'&&c<='9'||c=='_';}
    void NotifyReaderRows(IEnumerable<Row> values) {
        foreach(var row in values) {
            if(row.direction=="out"||CaptureProtocol.IsDisplayOnlyChannel(row.channel))continue;
            if(row.translationState!="pending"&&row.translationState!="original"&&!String.IsNullOrEmpty(row.translationState))continue;
            if(!(readerSoundWhisper&&row.kind=="whisper"||readerSoundKeywords&&ReaderKeywordMatch(row.original)))continue;
            // A nonmatching first segment must not consume its source ID before
            // another segment carrying a keyword arrives. Cooldown still consumes
            // an eligible source, so suppressed alerts are never replayed later.
            string id=String.IsNullOrEmpty(row.sourceId)?row.id:row.sourceId;if(String.IsNullOrEmpty(id)||!readerNotified.Add(id))continue;readerNotifiedOrder.Enqueue(id);if(readerNotifiedOrder.Count>1024)readerNotified.Remove(readerNotifiedOrder.Dequeue());
            DateTime now=DateTime.UtcNow;if((now-readerLastSoundUtc).TotalSeconds<15)continue;readerLastSoundUtc=now;try {readerSoundAction();}catch {}
        }
    }
    void ReaderToolsFixture(string root) {
        buffer.ClearQueue();var previousRows=Bridge.UpsertRows(new List<Row>(),rows);bool oldWhisper=readerSoundWhisper,oldKeywords=readerSoundKeywords,oldHighlight=initialHighlightEnabled;string oldWords=initialHighlightKeywords;Action oldSound=readerSoundAction;DateTime oldSoundTime=readerLastSoundUtc;var oldIds=new List<string>(readerNotifiedOrder);int sounds=0;
        try {
            readerSoundAction=delegate {sounds++;};readerSoundWhisper=true;readerSoundKeywords=false;readerNotified.Clear();readerNotifiedOrder.Clear();readerLastSoundUtc=DateTime.MinValue;
            var message=new Row {original="Uncached synthetic incoming whisper for immediate rendering.",who="Fixture sender",recipient="Fixture avatar",shard="Fixture realm",kind="whisper",direction="in",channel=77};
            buffer.Observe(new CaptureEvent {Id="immediate-reader-1:1",Channel=77,Row=message},true);int pending=buffer.Count;PublishOriginalRows();
            var placeholder=rows.Find(delegate(Row r){return r.original==message.original;});if(placeholder==null||placeholder.translationState!="pending"||placeholder.chinese!=message.original||sounds!=1||buffer.Count!=pending)throw new InvalidOperationException("Original did not appear before translation, or incoming private notification failed");
            string id=placeholder.id;long order=placeholder.order;var translated=buffer.Take();if(translated==null||translated.id!=id)throw new InvalidOperationException("Translation lost original stable identity");translationCache.Store(Provider,message.original,"离线夹具译文");Process(translated).GetAwaiter().GetResult();
            var updated=rows.FindAll(delegate(Row r){return r.id==id;});if(updated.Count!=1||updated[0].chinese!="离线夹具译文"||updated[0].translationState!="ready"||updated[0].order!=order||placeholder.chinese!=message.original)throw new InvalidOperationException("Translation did not replace exactly one stable original row or mutated its snapshot");
            NotifyReaderRows(updated);if(sounds!=1)throw new InvalidOperationException("Translation update repeated private notification");
            readerLastSoundUtc=DateTime.MinValue;NotifyReaderRows(new[]{new Row {id="outgoing-no-sound",sourceId="outgoing-no-sound",kind="whisper",direction="out",original="123"}});if(sounds!=1)throw new InvalidOperationException("Outgoing private echo played incoming sound");
            readerSoundWhisper=false;readerSoundKeywords=true;initialHighlightEnabled=true;initialHighlightKeywords="needle";readerLastSoundUtc=DateTime.MinValue;
            NotifyReaderRows(new[]{new Row {id="split-alert-0",sourceId="split-alert",original="ordinary segment"},new Row {id="split-alert-1500",sourceId="split-alert",original="A needle in the next segment"}});if(sounds!=2)throw new InvalidOperationException("Keyword after first split segment did not notify");
            NotifyReaderRows(new[]{new Row {id="split-alert-last",sourceId="split-alert",original="needle"}});if(sounds!=2)throw new InvalidOperationException("Split message repeated its alert");
            if(ReaderKeywordMatch("needless needlepoint")||!ReaderKeywordMatch("needle!")||!ReaderKeywordMatch("NEEDLE"))throw new InvalidOperationException("Keyword sound word boundaries differ from highlighting");
            NotifyReaderRows(new[]{new Row {id="cooldown-alert",sourceId="cooldown-alert",original="needle"}});if(sounds!=2)throw new InvalidOperationException("Sound cooldown ignored");readerLastSoundUtc=DateTime.MinValue;NotifyReaderRows(new[]{new Row {id="cooldown-alert",sourceId="cooldown-alert",original="needle"}});if(sounds!=2)throw new InvalidOperationException("Cooldown-suppressed sound replayed later");
            var archived=new List<Row>{new Row {translationState="pending"},new Row {translationState="ready"}};MarkPendingReaderRows(archived,"paused");if(archived[0].translationState!="paused"||archived[1].translationState!="ready")throw new InvalidOperationException("Restart archival did not preserve completed states");
            var failed=new Row {original="Synthetic failed original",who="Fixture",automatic=true,channel=77,id="failed-original",order=++buffer.OrderSequence};PreserveFailedOriginal(failed);var failure=Bridge.ReadRows(root).Find(delegate(Row r){return r.id==failed.id;});if(failure==null||failure.original!=failed.original||failure.chinese!=failed.original||failure.translationState!="failed")throw new InvalidOperationException("Terminal failure lost source text");
            Console.WriteLine("PASS: actual App publishes original before translation, same-ID replacement preserves order and snapshot, failed original retained, private alert once and outbound echo silent; no network");
        }finally {readerSoundWhisper=oldWhisper;readerSoundKeywords=oldKeywords;initialHighlightEnabled=oldHighlight;initialHighlightKeywords=oldWords;readerSoundAction=oldSound;readerLastSoundUtc=oldSoundTime;readerNotified.Clear();readerNotifiedOrder.Clear();foreach(string id in oldIds){readerNotified.Add(id);readerNotifiedOrder.Enqueue(id);}buffer.ClearQueue();translationCache.Clear();rows.Clear();rows.AddRange(previousRows);RecordRevision(PublishRows(root,rows,capture.Checked),false);}
    }
    void ReaderClipboardFixture(string root) {
        var previousRows=Bridge.UpsertRows(new List<Row>(),rows);Action<string> previousWriter=readerClipboardWrite;bool oldCapture=capture.Checked,oldInitializing=initializing;
        int writes=0;string copied=null;long gameNow=Bridge.UnixMilliseconds(DateTime.UtcNow)+8*60*60*1000L;
        try {
            rows.Clear();rows.Add(new Row {id="copy-fixture",who="本人",recipient="Other",original="Привет, traveler\nsource second line",chinese="你好，旅行者\n译文第二行",direction="out",channel=77});
            readerClipboardWrite=delegate(string value){writes++;copied=value;};EnsureReaderClipboardRoot(root);RecordRevision(PublishRows(root,rows,capture.Checked),false);
            ObserveReaderClipboardHeartbeat("CBRETURN|HEARTBEAT|"+publishedRevision+"|1|"+gameNow,DateTime.UtcNow);
            PublishReaderClipboardReceipt();if(readerClipboard.GamePublishedAtMs<gameNow||!File.ReadAllText(Path.Combine(Bridge.Addon(root),"Initial.lua")).Contains("clipboardGamePublishedAtMs="))throw new InvalidOperationException("Independent confirmed clipboard clock was not published");
            Func<string,string,string,long,string> wire=delegate(string id,string revision,string mode,long time){return "CBRETURN|CLIPBOARD|"+id+"|"+readerClipboard.Session+"|"+revision+"|copy-fixture|"+mode+"|"+time;};
            string first=wire(Guid.NewGuid().ToString("N"),publishedRevision,"translation",gameNow);ObserveReaderClipboard(first);if(writes!=1||copied!=rows[0].chinese||readerClipboard.State!="copied")throw new InvalidOperationException("Translation reference did not copy its retained translation");ObserveReaderClipboard(first);if(writes!=1)throw new InvalidOperationException("Replayed request overwrote the clipboard");
            ObserveReaderClipboard(wire(Guid.NewGuid().ToString("N"),publishedRevision,"original",gameNow));if(writes!=2||copied!=rows[0].original)throw new InvalidOperationException("Original after translation copied stale Chinese display text");
            ObserveReaderClipboard(wire(Guid.NewGuid().ToString("N"),publishedRevision,"name",gameNow));if(writes!=3||copied!="本人")throw new InvalidOperationException("Self name did not copy sender identity");
            ObserveReaderClipboard(wire(Guid.NewGuid().ToString("N"),publishedRevision,"both",gameNow));if(writes!=4||copied!=rows[0].original+Environment.NewLine+rows[0].chinese)throw new InvalidOperationException("Bilingual copy did not preserve multiline source");
            ObserveReaderClipboard(wire(Guid.NewGuid().ToString("N"),"old_revision","original",gameNow));ObserveReaderClipboard(wire(Guid.NewGuid().ToString("N"),publishedRevision,"original",gameNow-16000));ObserveReaderClipboard(wire(Guid.NewGuid().ToString("N"),publishedRevision,"original",gameNow).Replace(readerClipboard.Session,new string('f',32)));if(writes!=4)throw new InvalidOperationException("Stale time, revision or foreign clipboard session was accepted");
            initializing=true;capture.Checked=false;initializing=oldInitializing;ObserveReaderClipboardHeartbeat("CBRETURN|HEARTBEAT|"+publishedRevision+"|0|"+gameNow,DateTime.UtcNow);
            ObserveReaderClipboard(wire(Guid.NewGuid().ToString("N"),publishedRevision,"original",gameNow));if(writes!=5||copied!=rows[0].original)throw new InvalidOperationException("Paused translation blocked an explicit reader copy");
            readerClipboardWrite=delegate(string value){throw new System.Runtime.InteropServices.ExternalException("Synthetic clipboard lock");};ObserveReaderClipboard(wire(Guid.NewGuid().ToString("N"),publishedRevision,"name",gameNow));if(readerClipboard.State!="failed")throw new InvalidOperationException("Clipboard lock did not produce a manual-copy fallback receipt");
            readerClipboardWrite=delegate(string value){writes++;copied=value;};string missing=wire(Guid.NewGuid().ToString("N"),publishedRevision,"original",gameNow).Replace("|copy-fixture|","|trimmed-row|");ObserveReaderClipboard(missing);if(readerClipboard.State!="missing"||writes!=5)throw new InvalidOperationException("Missing retained row copied unrelated content");
            string file=Path.Combine(Bridge.Addon(root),"Initial.lua"),saved=file+".clipboard-fixture";File.Move(file,saved);Directory.CreateDirectory(file);
            try {ObserveReaderClipboard(wire(Guid.NewGuid().ToString("N"),publishedRevision,"original",gameNow));if(!readerClipboardPublishPending||writes!=6)throw new InvalidOperationException("Failed receipt publication lost copied state");}
            finally {Directory.Delete(file);File.Move(saved,file);}
            PublishReaderClipboardReceipt();if(readerClipboardPublishPending||writes!=6||!File.ReadAllText(file).Contains("clipboardState=\"copied\""))throw new InvalidOperationException("Receipt retry rewrote clipboard or lost success");
            readerClipboardHeartbeatUtc=DateTime.UtcNow.AddSeconds(-36);ObserveReaderClipboard(wire(Guid.NewGuid().ToString("N"),publishedRevision,"original",gameNow));if(writes!=6)throw new InvalidOperationException("Disconnected helper accepted a stale copy interaction");
            Console.WriteLine("PASS: explicit reference-only game clipboard bridge resolves retained source independently of display, self sender and bilingual text; session/revision/time/heartbeat/replay checks, paused operation, locked/missing fallback and publication-only retry; injected clipboard, no user clipboard or network");
        }finally {readerClipboardWrite=previousWriter;initializing=true;capture.Checked=oldCapture;initializing=oldInitializing;rows.Clear();rows.AddRange(previousRows);readerClipboard.Id=readerClipboard.State=null;readerClipboardPublishPending=false;ResetReaderClipboardHeartbeat();RecordRevision(PublishRows(root,rows,capture.Checked),false);}
    }
    void ShowReaderHistory(Action<Form> inspect=null) {
        List<ReaderFavorite> favorites;try {favorites=ReaderLibrary.Load(readerFavoritesFile);}catch(Exception ex) {MessageBox.Show(this,ex.Message,"收藏未读取",MessageBoxButtons.OK,MessageBoxIcon.Information);return;}
        using(var window=new Form {Text="本机聊天记录 · 搜索与收藏",StartPosition=FormStartPosition.CenterParent,Size=new Size(880,650),MinimumSize=new Size(620,450),Font=Font,BackColor=Theme.Canvas}) {
            var panel=new TableLayoutPanel {Dock=DockStyle.Fill,Padding=new Padding(14),ColumnCount=1,RowCount=5};panel.ColumnStyles.Add(new ColumnStyle(SizeType.Percent,100));panel.RowStyles.Add(new RowStyle(SizeType.Absolute));panel.RowStyles.Add(new RowStyle(SizeType.Percent,65));panel.RowStyles.Add(new RowStyle(SizeType.Percent,35));panel.RowStyles.Add(new RowStyle(SizeType.Absolute));panel.RowStyles.Add(new RowStyle(SizeType.Absolute));window.Controls.Add(panel);
            // Fixed rows avoid WinForms FlowLayoutPanel reporting a preferred
            // height one pixel shorter than its wrapped ComboBox controls.
            // The edit fields stretch with the window; filters never wrap into
            // the result list while the form is being shown or resized.
            var filters=new TableLayoutPanel {Dock=DockStyle.Fill,ColumnCount=2,RowCount=2,AccessibleName="聊天记录筛选栏"};filters.ColumnStyles.Add(new ColumnStyle(SizeType.Percent,50));filters.ColumnStyles.Add(new ColumnStyle(SizeType.Percent,50));filters.RowStyles.Add(new RowStyle(SizeType.Percent,50));filters.RowStyles.Add(new RowStyle(SizeType.Percent,50));
            var query=new TextBox {Dock=DockStyle.Fill,MaxLength=100,AccessibleName="搜索聊天正文和译文"};var person=new TextBox {Dock=DockStyle.Fill,MaxLength=100,AccessibleName="按昵称筛选聊天"};
            var channel=new ComboBox {Dock=DockStyle.Fill,DropDownStyle=ComboBoxStyle.DropDownList,AccessibleName="按频道筛选聊天"};var sessions=new ComboBox {Dock=DockStyle.Fill,DropDownStyle=ComboBoxStyle.DropDownList,AccessibleName="按会话筛选聊天"};var onlyFavorites=new CheckBox {Text="只看收藏",AutoSize=true,Anchor=AnchorStyles.Left,AccessibleName="只看收藏的消息"};
            foreach(var entry in new[]{new KeyValuePair<string,TextBox>("搜索",query),new KeyValuePair<string,TextBox>("昵称",person)}) {var field=new TableLayoutPanel {Dock=DockStyle.Fill,ColumnCount=2,RowCount=1,Margin=Padding.Empty};field.ColumnStyles.Add(new ColumnStyle(SizeType.AutoSize));field.ColumnStyles.Add(new ColumnStyle(SizeType.Percent,100));var caption=Label(entry.Key);caption.Anchor=AnchorStyles.Left;caption.Margin=new Padding(0,0,6,0);field.Controls.Add(caption,0,0);field.Controls.Add(entry.Value,1,0);filters.Controls.Add(field,entry.Value==query?0:1,0);}
            var filterChoices=new TableLayoutPanel {Dock=DockStyle.Fill,ColumnCount=3,RowCount=1,Margin=Padding.Empty};filterChoices.ColumnStyles.Add(new ColumnStyle(SizeType.Percent,50));filterChoices.ColumnStyles.Add(new ColumnStyle(SizeType.Percent,50));filterChoices.ColumnStyles.Add(new ColumnStyle(SizeType.AutoSize));filterChoices.Controls.Add(channel,0,0);filterChoices.Controls.Add(sessions,1,0);filterChoices.Controls.Add(onlyFavorites,2,0);filters.Controls.Add(filterChoices,0,1);filters.SetColumnSpan(filterChoices,2);panel.Controls.Add(filters,0,0);
            var grid=new DataGridView {Dock=DockStyle.Fill,ReadOnly=true,AllowUserToAddRows=false,AllowUserToDeleteRows=false,AutoGenerateColumns=false,MultiSelect=false,SelectionMode=DataGridViewSelectionMode.FullRowSelect,RowHeadersVisible=false,BackgroundColor=Color.White,GridColor=Theme.Line,BorderStyle=BorderStyle.FixedSingle,EnableHeadersVisualStyles=false,ColumnHeadersHeightSizeMode=DataGridViewColumnHeadersHeightSizeMode.AutoSize,AutoSizeColumnsMode=DataGridViewAutoSizeColumnsMode.Fill,AccessibleName="保留的聊天消息列表"};
            grid.ColumnHeadersDefaultCellStyle.BackColor=Theme.Canvas;grid.ColumnHeadersDefaultCellStyle.ForeColor=Theme.Muted;grid.DefaultCellStyle.ForeColor=Theme.Ink;grid.DefaultCellStyle.SelectionBackColor=Color.FromArgb(230,235,255);grid.DefaultCellStyle.SelectionForeColor=Theme.Ink;
            // Keep seconds visible even at the minimum client width. The session
            // selector is above the grid, while column zero contains time only.
            grid.Font=window.Font;
            int timeWidth=TextRenderer.MeasureText("12-31 23:59:59",grid.Font).Width+14;
            grid.Columns.Add(new DataGridViewTextBoxColumn {HeaderText="时间",MinimumWidth=timeWidth,AutoSizeMode=DataGridViewAutoSizeColumnMode.AllCells});
            grid.Columns.Add(new DataGridViewTextBoxColumn {HeaderText="频道／发言者",FillWeight=35});
            grid.Columns.Add(new DataGridViewTextBoxColumn {HeaderText="正文或译文",FillWeight=65});
            panel.Controls.Add(grid,0,1);
            var detail=new TextBox {Multiline=true,ReadOnly=true,ScrollBars=ScrollBars.Vertical,Dock=DockStyle.Fill,BackColor=Color.White,ForeColor=Theme.Ink,BorderStyle=BorderStyle.FixedSingle,AccessibleName="所选消息原文与译文，可用 Ctrl+C 复制"};panel.Controls.Add(detail,0,2);
            var actions=new FlowLayoutPanel {Dock=DockStyle.Fill,WrapContents=false,AccessibleName="聊天记录操作栏"};var copyButton=new SoftButton {Text="复制 ▾",AccessibleName="复制所选消息"};var copyMenu=new ContextMenuStrip();window.Disposed+=delegate {copyMenu.Dispose();};var original=new ToolStripMenuItem("复制原文");var translated=new ToolStripMenuItem("复制译文");var bilingual=new ToolStripMenuItem("复制双语");copyMenu.Items.AddRange(new ToolStripItem[]{original,translated,bilingual});copyButton.ContextMenuStrip=copyMenu;copyButton.Click+=delegate {copyMenu.Show(copyButton,new Point(0,copyButton.Height));};var favorite=new SoftButton {Text="收藏所选",AccessibleName="收藏或移除所选消息"};var refresh=new SoftButton {Text="刷新列表"};foreach(var c in new[]{copyButton,favorite,refresh})actions.Controls.Add(c);panel.Controls.Add(actions,0,3);
            var hint=Muted("只搜索当前已保留消息；上一会话链接只保留文字。收藏仅在主动操作时落盘。");panel.Controls.Add(hint,0,4);
            bool arranging=false;Action fitHistory=delegate {if(arranging)return;arranging=true;try {int controlHeight=Math.Max(query.PreferredHeight,Math.Max(channel.PreferredHeight,sessions.PreferredHeight));panel.RowStyles[0].Height=2*(controlHeight+10)+filters.Margin.Vertical;panel.RowStyles[3].Height=Math.Max(copyButton.GetPreferredSize(Size.Empty).Height,Math.Max(favorite.GetPreferredSize(Size.Empty).Height,refresh.GetPreferredSize(Size.Empty).Height))+copyButton.Margin.Vertical+actions.Margin.Vertical;hint.MaximumSize=new Size(Math.Max(200,panel.ClientSize.Width-panel.Padding.Horizontal-hint.Margin.Horizontal),0);panel.RowStyles[4].Height=hint.GetPreferredSize(hint.MaximumSize).Height+hint.Margin.Vertical;}finally {arranging=false;}};panel.SizeChanged+=delegate {fitHistory();};hint.TextChanged+=delegate {fitHistory();};window.Shown+=delegate {fitHistory();};fitHistory();
            var channelIds=new List<int?> {null};var sessionIds=new List<string> {null};List<Row> snapshot=new List<Row>();Row selected=null;bool refreshing=false;
            Action updateSelection=delegate {if(refreshing)return;selected=grid.SelectedRows.Count==0?null:grid.SelectedRows[0].Tag as Row;detail.Text=selected==null?"":ReaderLibrary.CopyText(selected,2);bool exists=selected!=null&&favorites.Exists(delegate(ReaderFavorite f) {return f.Id==selected.id;});favorite.Text=exists?"移除收藏":"收藏所选";copyButton.Enabled=original.Enabled=translated.Enabled=bilingual.Enabled=favorite.Enabled=selected!=null;};
            Action filter=delegate {
                if(refreshing)return;string selectedId=selected==null?null:selected.id;int first=grid.FirstDisplayedScrollingRowIndex;var anchor=first>=0&&first<grid.Rows.Count?grid.Rows[first].Tag as Row:null;int selectedIndex=-1,anchorIndex=-1;refreshing=true;
                try {
                    grid.Rows.Clear();int? ch=channel.SelectedIndex>=0&&channel.SelectedIndex<channelIds.Count?channelIds[channel.SelectedIndex]:null;string session=sessions.SelectedIndex>=0&&sessions.SelectedIndex<sessionIds.Count?sessionIds[sessions.SelectedIndex]:null;
                    foreach(Row row in snapshot) {if(session!=null&&row.session!=session||!ReaderLibrary.Matches(row,query.Text,ch,person.Text))continue;if(onlyFavorites.Checked&&!favorites.Exists(delegate(ReaderFavorite f) {return f.Id==row.id;}))continue;
                        string time=row.capturedAtMs>0?ReaderLibrary.DisplayTime(row.capturedAtMs):"时间未知";int at=grid.Rows.Add(time,CaptureProtocol.ChannelName(row.channel)+" · "+(row.direction=="out"&&!String.IsNullOrWhiteSpace(row.recipient)?"我 → "+row.recipient:row.who)+(String.IsNullOrEmpty(row.shard)?"":"@"+row.shard),String.IsNullOrWhiteSpace(row.chinese)?row.original:row.chinese);grid.Rows[at].Tag=row;
                        if(selectedId!=null&&row.id==selectedId)selectedIndex=at;if(anchor!=null&&row.id==anchor.id)anchorIndex=at;
                    }
                    if(grid.Rows.Count>0){if(selectedIndex<0)selectedIndex=0;grid.CurrentCell=grid.Rows[selectedIndex].Cells[0];grid.Rows[selectedIndex].Selected=true;if(anchorIndex>=0&&grid.IsHandleCreated&&grid.Visible)grid.FirstDisplayedScrollingRowIndex=anchorIndex;}
                    hint.Text="显示 "+grid.Rows.Count+" 条；当前保留 "+rows.Count+" 条，收藏 "+favorites.Count+" / 100 条。仅搜索插件已收到并保留的记录。";
                }finally {refreshing=false;}updateSelection();
            };
            Action reload=delegate {
                int? previousChannel=channel.SelectedIndex>=0&&channel.SelectedIndex<channelIds.Count?channelIds[channel.SelectedIndex]:null;string previousSession=sessions.SelectedIndex>=0&&sessions.SelectedIndex<sessionIds.Count?sessionIds[sessions.SelectedIndex]:null;
                refreshing=true;channel.BeginUpdate();sessions.BeginUpdate();try {
                    snapshot=Bridge.UpsertRows(new List<Row>(),rows);var seen=new HashSet<string>();foreach(var row in snapshot)if(row.id!=null)seen.Add(row.id);foreach(var f in favorites)if(seen.Add(f.Id))snapshot.Add(f.ToRow());
                    channelIds.Clear();channelIds.Add(null);channel.Items.Clear();channel.Items.Add("全部频道");sessionIds.Clear();sessionIds.Add(null);sessions.Items.Clear();sessions.Items.Add("全部会话");var cs=new SortedSet<int>();var ss=new HashSet<string>();foreach(var row in snapshot){cs.Add(row.channel);if(!String.IsNullOrEmpty(row.session)&&ss.Add(row.session)){sessionIds.Add(row.session);sessions.Items.Add("登录会话 "+(sessionIds.Count-1).ToString());}}foreach(int c in cs){channelIds.Add(c);channel.Items.Add(CaptureProtocol.ChannelName(c));}channel.SelectedIndex=Math.Max(0,channelIds.IndexOf(previousChannel));sessions.SelectedIndex=Math.Max(0,sessionIds.IndexOf(previousSession));
                }finally {sessions.EndUpdate();channel.EndUpdate();refreshing=false;}filter();
            };
            grid.SelectionChanged+=delegate {updateSelection();};query.TextChanged+=delegate {filter();};person.TextChanged+=delegate {filter();};channel.SelectedIndexChanged+=delegate {filter();};sessions.SelectedIndexChanged+=delegate {filter();};onlyFavorites.CheckedChanged+=delegate {filter();};refresh.Click+=delegate {reload();};
            Action<int> copy=delegate(int mode) {if(selected==null)return;try {string value=ReaderLibrary.CopyText(selected,mode);if(value.Length>0)Clipboard.SetText(value);hint.Text="已复制所选消息。";}catch {hint.Text="剪贴板暂不可用，请在下方详情中选中文字后按 Ctrl+C。";}};original.Click+=delegate {copy(0);};translated.Click+=delegate {copy(1);};bilingual.Click+=delegate {copy(2);};
            favorite.Click+=delegate {if(selected==null)return;try {var nextFavorites=new List<ReaderFavorite>(favorites);int index=nextFavorites.FindIndex(delegate(ReaderFavorite f){return f.Id==selected.id;});if(index>=0)nextFavorites.RemoveAt(index);else nextFavorites.Add(ReaderFavorite.From(selected));ReaderLibrary.Save(readerFavoritesFile,nextFavorites);favorites=nextFavorites;if(onlyFavorites.Checked||!rows.Exists(delegate(Row row) {return row.id==selected.id;}))reload();else {updateSelection();hint.Text="显示 "+grid.Rows.Count+" 条；当前保留 "+rows.Count+" 条，收藏 "+favorites.Count+" / 100 条。仅搜索插件已收到并保留的记录。";}}catch(Exception ex){hint.Text=ex.Message;}};reload();if(inspect==null)window.ShowDialog(this);else inspect(window);
        }
    }
    static Control FindReaderControl(Control parent,string accessibleName) {
        if(parent.AccessibleName==accessibleName)return parent;foreach(Control child in parent.Controls) {var found=FindReaderControl(child,accessibleName);if(found!=null)return found;}return null;
    }
    static void CheckReaderBounds(Control parent,Size windowSize) {
        foreach(Control child in parent.Controls) {
            if(!child.Visible)continue;
            if(!parent.ClientRectangle.Contains(child.Bounds))throw new InvalidOperationException("History control clipped at "+windowSize+"; parent="+parent.GetType().Name+"/"+parent.AccessibleName+"; child="+child.GetType().Name+"/"+child.AccessibleName+"; bounds="+child.Bounds+"; parentClient="+parent.ClientRectangle);
            // Native DataGridView scrollbars and cells have their own clipping
            // behavior. Check the app's layout containers and leaf controls.
            if(!(child is DataGridView))CheckReaderBounds(child,windowSize);
        }
    }
    void ReaderWindowFixture(string directory) {
        var previousRows=Bridge.UpsertRows(new List<Row>(),rows);int tab=tabs.SelectedIndex;Size previousSize=Size;long timestamp=Bridge.UnixMilliseconds(DateTime.UtcNow);
        try {
            rows.Clear();rows.Add(new Row {id="reader-window-1",who="旅行者 Alice",recipient="我",shard="测试服",original="A needle in a synthetic message",chinese="这是一条离线私聊夹具",channel=77,kind="whisper",direction="in",session="fixture-session-1",capturedAtMs=timestamp});
            rows.Add(new Row {id="reader-window-2",who="我",recipient="旅行者 Alice",shard="测试服",original="Synthetic reply",chinese="离线回复",channel=77,kind="whisper",direction="out",session="fixture-session-1",capturedAtMs=timestamp});
            rows.Add(new Row {id="reader-window-3",who="系统",original="Fixture quest complete",chinese="测试任务已交付",channel=-10105,session="fixture-session-0",capturedAtMs=timestamp-1000});
            ShowReaderHistory(delegate(Form window) {
                window.Show(this);Application.DoEvents();
                var grid=(DataGridView)FindReaderControl(window,"保留的聊天消息列表");var query=(TextBox)FindReaderControl(window,"搜索聊天正文和译文");var people=(TextBox)FindReaderControl(window,"按昵称筛选聊天");var detail=(TextBox)FindReaderControl(window,"所选消息原文与译文，可用 Ctrl+C 复制");
                if(grid==null||query==null||people==null||detail==null||grid.Rows.Count!=3||!detail.ReadOnly)throw new InvalidOperationException("Actual history window is missing read-only records or filters");
                query.Text="needle";Application.DoEvents();if(grid.Rows.Count!=1)throw new InvalidOperationException("Actual history search does not filter original text");query.Text="";people.Text="Alice";Application.DoEvents();if(grid.Rows.Count!=2)throw new InvalidOperationException("Actual history person filter does not include counterpart");people.Text="";
                var favorite=(SoftButton)FindReaderControl(window,"收藏或移除所选消息");var only=(CheckBox)FindReaderControl(window,"只看收藏的消息");
                if(favorite==null||only==null)throw new InvalidOperationException("Explicit favorite controls missing");
                var channels=(ComboBox)FindReaderControl(window,"按频道筛选聊天");var sessions=(ComboBox)FindReaderControl(window,"按会话筛选聊天");SoftButton refresh=null;foreach(Control sibling in favorite.Parent.Controls)if(sibling is SoftButton&&sibling.Text=="刷新列表")refresh=(SoftButton)sibling;
                channels.SelectedItem=CaptureProtocol.ChannelName(77);for(int i=1;i<sessions.Items.Count;i++) {sessions.SelectedIndex=i;if(grid.Rows.Count==2)break;}int selectedSession=sessions.SelectedIndex;Row chosen=null;
                if(grid.Rows.Count!=2||refresh==null)throw new InvalidOperationException("History filter fixture did not select its two same-session rows");grid.CurrentCell=grid.Rows[1].Cells[0];grid.Rows[1].Selected=true;chosen=(Row)grid.Rows[1].Tag;
                var copyButton=(SoftButton)FindReaderControl(window,"复制所选消息");if(copyButton==null||copyButton.ContextMenuStrip==null||copyButton.ContextMenuStrip.Items.Count!=3)throw new InvalidOperationException("Compact history copy actions are missing");
                refresh.PerformClick();DataGridViewRow keptRow=grid.SelectedRows[0];favorite.PerformClick();if(channels.SelectedIndex==0||sessions.SelectedIndex!=selectedSession||grid.Rows.Count!=2||grid.SelectedRows[0]!=keptRow||((Row)grid.SelectedRows[0].Tag).id!=chosen.id||favorite.Text!="移除收藏")throw new InvalidOperationException("Manual reload or favorite reset a channel, session, selected ID or row instance");favorite.PerformClick();channels.SelectedIndex=0;sessions.SelectedIndex=0;
                grid.Rows[0].Selected=true;favorite.PerformClick();only.Checked=true;Application.DoEvents();if(grid.Rows.Count!=1||favorite.Text!="移除收藏")throw new InvalidOperationException("Favorite click did not store exactly one explicit selection");favorite.PerformClick();Application.DoEvents();if(grid.Rows.Count!=0)throw new InvalidOperationException("Favorite removal failed");only.Checked=false;Application.DoEvents();
                foreach(Size size in new[]{new Size(880,650),window.MinimumSize,new Size(740,520),new Size(1100,720),new Size(620,650),new Size(880,450),new Size(880,650)}) {window.Size=size;Application.DoEvents();CheckReaderBounds(window,size);
                    foreach(DataGridViewRow displayed in grid.Rows) {
                        var timeCell=displayed.Cells[0];
                        if(timeCell.Size.Width<TextRenderer.MeasureText(Convert.ToString(timeCell.FormattedValue),grid.Font).Width+4)
                            throw new InvalidOperationException("History timestamp clipped at "+size+"; cell="+timeCell.Size.Width+"; font="+grid.Font);
                    }
                    var viewport=window.RectangleToScreen(window.ClientRectangle);foreach(Control child in ((TableLayoutPanel)window.Controls[0]).Controls)if(child.Visible&&!viewport.Contains(child.RectangleToScreen(child.ClientRectangle)))throw new InvalidOperationException("History window clipped a control at "+size+"; type="+child.GetType().Name+"; accessible="+(child.AccessibleName??"")+"; bounds="+child.Bounds+"; client="+child.ClientSize+"; screen="+child.RectangleToScreen(child.ClientRectangle)+"; viewport="+viewport+"; rows="+String.Join(",",((TableLayoutPanel)window.Controls[0]).GetRowHeights()));if(grid.DisplayedRowCount(false)<Math.Min(3,grid.Rows.Count)||copyButton.Top!=refresh.Top||copyButton.Top!=favorite.Top)throw new InvalidOperationException("Compact history toolbar displaced the result list at "+size);using(var bitmap=new Bitmap(window.Width,window.Height)){window.DrawToBitmap(bitmap,new Rectangle(Point.Empty,bitmap.Size));bitmap.Save(Path.Combine(directory,"reader-history-"+size.Width+"x"+size.Height+".png"),System.Drawing.Imaging.ImageFormat.Png);}}
                window.Close();
            });
            tabs.SelectedIndex=1;var toggle=(SoftButton)FindReaderControl(tabs.TabPages[1],"聊天记录与提醒");if(toggle==null)throw new InvalidOperationException("Reader settings section missing");toggle.PerformClick();ReflowReading();Application.DoEvents();CaptureImage(Path.Combine(directory,"reader-settings.png"),true);toggle.PerformClick();
            Console.WriteLine("PASS: actual history window filters original and counterpart, explicit favorites add/remove in memory, read-only selection, normal/compact/intermediate resizing, recursive filter/action bounds and reader settings screenshots; no clipboard, user storage or live game");
        }finally {rows.Clear();rows.AddRange(previousRows);Size=previousSize;tabs.SelectedIndex=tab;ReflowReading();}
    }

}
}
