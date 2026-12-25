using System;
using System.Collections.Generic;
using System.IO;
using System.Text;
using System.Web.Script.Serialization;

namespace ChatBridgeReturn {
// Deliberately not an App/preferences/log serializer. No private text, paths,
// identifiers, timestamps, credentials or cached values enter this contract.
public sealed class DiagnosticsSnapshot {
    public string Provider,ServiceState,ComposeState;
    public bool GameSelected,Attached,CaptureEnabled,Connected,Busy;
    public int HeartbeatAgeSeconds=-1,RetryAfterSeconds,UptimeSeconds,RefreshSeconds;
    public int ConfirmedSnapshotAgeSeconds=-1,GameClockAgeSeconds=-1,LastPluginIssueAgeSeconds=-1;
    public bool PublicationWriteFailed;
    public string LastPluginIssue;
    public string LastServiceProvider,LastServiceFailure;
    public int LastServiceHttpStatus,LastServiceFailureAgeSeconds=-1;
    public long FeedRetries;
    public int QueueDepth,QueueLimit,CacheEntries;
    public long Received,Translated,Retries,Failed,Dropped,ChineseSkipped,CacheHits;
}
public static class RuntimeDiagnostics {
    static readonly Dictionary<string,string> PluginMessages=new Dictionary<string,string>(StringComparer.Ordinal) {
        {"REFRESH_RETRY","游戏未收到完整数据，正在重新同步。"},
        {"REFRESH_FAILED","游戏刷新失败，正在重试。"},
        {"REFRESH_FEED_UNAVAILABLE","请确认已启用“巫师之怒翻译同步”。游戏会自动重试连接。"},
        {"FEED_REGISTER_FAILED","游戏同步模块未能启动定时器，正在重试。"},
        {"FEED_PREPARE_FAILED","游戏同步模块未能整理聊天数据，正在重试。"},
        {"FEED_SEND_FAILED","同步模块向聊天窗口传送数据失败，正在重试。"},
        {"CAPTURE_ERROR","插件遇到无法读取的游戏事件。"},
        {"TIMER_CAPTURE_FAILED","游戏聊天采集暂时异常，下次计时会重试。"},
        {"TIMER_SESSION_FAILED","插件暂未确认本次同步，正在重试。"},
        {"TIMER_UI_FAILED","游戏窗口状态更新失败，正在重试。"},
        {"TIMER_PAINT_FAILED","游戏聊天窗口暂时无法更新，正在重试。"},
        {"RENDER_FAILED","插件未能显示聊天窗口，请检查游戏内插件状态。"}
    };
    internal static string PluginIssue(string line,int marker) {
        int start=marker+"CBRETURN|".Length;
        int end=line.IndexOf('|',start);
        if(end<0)end=line.Length;
        if(end-start>40)return null;
        string code=line.Substring(start,end-start).TrimEnd(' ','\t','\r');
        if(!PluginMessages.ContainsKey(code))return null;
        // Opaque enums still allow an official reload, and transitional states
        // are expected during startup. Neither alone proves delivery failed.
        if(code=="REFRESH_FEED_UNAVAILABLE"&&(line.Contains("|state_opaque|")||line.Contains("|state_wait|")))return null;
        return code;
    }
    internal static string PluginMessage(string code) {return PluginMessages[code];}
    static readonly string[] ServiceFailures={"request_interval","quota_exhausted","access_or_rate_limit","invalid_key","insufficient_balance","connection_or_timeout","http_error"};
    internal static string ServiceFailure(string provider,DeepSeekException failure) {
        if(failure==null)return "unknown";
        if(failure.Kind==TranslationFailureKind.RequestInterval)return "request_interval";
        if(failure.Kind==TranslationFailureKind.QuotaExhausted)return "quota_exhausted";
        if(failure.Kind==TranslationFailureKind.QuotaOrRateLimited||failure.Status==429)return "access_or_rate_limit";
        if(provider==TranslationServices.DeepSeekProvider&&failure.Status==401)return "invalid_key";
        if(provider==TranslationServices.DeepSeekProvider&&failure.Status==402)return "insufficient_balance";
        return failure.HttpStatus==0?"connection_or_timeout":"http_error";
    }
    static int Nonnegative(int value) {return Math.Max(0,value);}
    static long Nonnegative(long value) {return Math.Max(0,value);}
    static string State(string value,string empty,string[] allowed) {
        if(String.IsNullOrEmpty(value))return empty;
        foreach(string candidate in allowed)if(value==candidate)return candidate;
        return "unknown";
    }
    public static int Seconds(TimeSpan duration) {
        return (int)Math.Min(Int32.MaxValue,Math.Max(0,Math.Ceiling(duration.TotalSeconds)));
    }
    public static string Serialize(DiagnosticsSnapshot snapshot) {
        if(snapshot==null)throw new ArgumentNullException("snapshot");
        // Explicit keys and fixed string vocabularies are the privacy boundary.
        var values=new Dictionary<string,object> {
            {"schema",2},{"app_version",Distribution.Version},
            {"provider",TranslationServices.NormalizeProvider(snapshot.Provider)},
            {"game_selected",snapshot.GameSelected},{"attached",snapshot.Attached},
            {"capture_enabled",snapshot.CaptureEnabled},{"connected",snapshot.Connected},
            {"busy",snapshot.Busy},{"uptime_seconds",Nonnegative(snapshot.UptimeSeconds)},
            {"heartbeat_age_seconds",Math.Max(-1,snapshot.HeartbeatAgeSeconds)},
            {"confirmed_snapshot_age_seconds",Math.Max(-1,snapshot.ConfirmedSnapshotAgeSeconds)},
            {"game_clock_age_seconds",Math.Max(-1,snapshot.GameClockAgeSeconds)},
            {"publication_write_failed",snapshot.PublicationWriteFailed},
            {"feed_retries",Nonnegative(snapshot.FeedRetries)},
            {"last_plugin_issue",snapshot.LastPluginIssue==null?"none":PluginMessages.ContainsKey(snapshot.LastPluginIssue)?snapshot.LastPluginIssue:"unknown"},
            {"last_plugin_issue_age_seconds",Math.Max(-1,snapshot.LastPluginIssueAgeSeconds)},
            {"last_service_provider",State(snapshot.LastServiceProvider,"none",TranslationServices.ProviderIds)},
            {"last_service_failure",State(snapshot.LastServiceFailure,"none",ServiceFailures)},
            {"last_service_http_status",snapshot.LastServiceHttpStatus>=100&&snapshot.LastServiceHttpStatus<=599?snapshot.LastServiceHttpStatus:0},
            {"last_service_failure_age_seconds",Math.Max(-1,snapshot.LastServiceFailureAgeSeconds)},
            {"retry_after_seconds",Nonnegative(snapshot.RetryAfterSeconds)},
            {"refresh_seconds",Math.Max(2,Math.Min(60,snapshot.RefreshSeconds))},
            {"queue_depth",Nonnegative(snapshot.QueueDepth)},
            {"queue_limit",Nonnegative(snapshot.QueueLimit)},
            {"received",Nonnegative(snapshot.Received)},
            {"translated",Nonnegative(snapshot.Translated)},
            {"retries",Nonnegative(snapshot.Retries)},{"failed",Nonnegative(snapshot.Failed)},
            {"dropped",Nonnegative(snapshot.Dropped)},
            {"chinese_skipped",Nonnegative(snapshot.ChineseSkipped)},
            {"cache_entries",Math.Max(0,Math.Min(TranslationCache.MaximumEntries,snapshot.CacheEntries))},
            {"cache_hits",Nonnegative(snapshot.CacheHits)},
            {"service_state",State(snapshot.ServiceState,"none",new[]{"warning","error"})},
            {"compose_state",State(snapshot.ComposeState,"idle",new[]{"queued","processing","ready","complete","failed","cancelled"})}
        };
        return new JavaScriptSerializer().Serialize(values)+Environment.NewLine;
    }
    public static void WriteReport(string path,DiagnosticsSnapshot snapshot) {
        string content=Serialize(snapshot);path=Path.GetFullPath(path);
        if(!String.Equals(Path.GetExtension(path),".json",StringComparison.OrdinalIgnoreCase))
            throw new IOException("请选择 JSON 文件。");
        Bridge.Plain(Path.GetDirectoryName(path));
        if(File.Exists(path)&&(File.GetAttributes(path)&FileAttributes.ReparsePoint)!=0)
            throw new IOException("诊断文件不能是链接。");
        string temporary=path+"."+Guid.NewGuid().ToString("N")+".new";
        try {
            File.WriteAllText(temporary,content,new UTF8Encoding(false));
            if(File.Exists(path)) {
                // Preserve existing user bytes before an atomic replacement.
                File.Copy(path,path+"."+Guid.NewGuid().ToString("N")+".previous",false);
                File.Replace(temporary,path,null);
            }else File.Move(temporary,path);
        }finally {if(File.Exists(temporary))File.Delete(temporary);}
    }
    static void Check(bool condition,string message) {
        if(!condition)throw new InvalidOperationException("Runtime diagnostics: "+message);
    }
    public static void RunTests() {
        const string privateValue="PRIVATE_CHAT_KEY_PATH_SENTINEL";
        var snapshot=new DiagnosticsSnapshot {Provider=privateValue,ServiceState=privateValue,ComposeState=privateValue,LastPluginIssue=privateValue,
            LastServiceProvider=privateValue,LastServiceFailure=privateValue,LastServiceHttpStatus=999,LastServiceFailureAgeSeconds=-70,
            ConfirmedSnapshotAgeSeconds=-30,GameClockAgeSeconds=-80,FeedRetries=-1,LastPluginIssueAgeSeconds=-90,
            CacheEntries=Int32.MaxValue,Received=-1,HeartbeatAgeSeconds=-90,RetryAfterSeconds=-1,RefreshSeconds=999};
        string json=Serialize(snapshot);
        var values=new JavaScriptSerializer().Deserialize<Dictionary<string,object>>(json);
        string[] keys={"schema","app_version","provider","game_selected","attached","capture_enabled","connected","busy","uptime_seconds","heartbeat_age_seconds",
            "confirmed_snapshot_age_seconds","game_clock_age_seconds","publication_write_failed","feed_retries","last_plugin_issue","last_plugin_issue_age_seconds",
            "last_service_provider","last_service_failure","last_service_http_status","last_service_failure_age_seconds",
            "retry_after_seconds","refresh_seconds","queue_depth","queue_limit","received","translated","retries","failed","dropped","chinese_skipped","cache_entries","cache_hits","service_state","compose_state"};
        Check(values.Count==keys.Length&&!json.Contains(privateValue),"unexpected fields or private string");
        foreach(string key in keys)Check(values.ContainsKey(key),"missing allowlisted key: "+key);
        Check((string)values["provider"]==TranslationServices.DefaultProvider&&(string)values["service_state"]=="unknown"&&(string)values["compose_state"]=="unknown","string whitelist");
        Check((int)values["cache_entries"]==256&&(int)values["received"]==0&&(int)values["heartbeat_age_seconds"]==-1&&(int)values["retry_after_seconds"]==0&&(int)values["refresh_seconds"]==60,"numeric bounds");
        Check((int)values["schema"]==2&&(string)values["last_plugin_issue"]=="unknown"&&(int)values["feed_retries"]==0&&
            (int)values["confirmed_snapshot_age_seconds"]==-1&&(int)values["game_clock_age_seconds"]==-1&&(int)values["last_plugin_issue_age_seconds"]==-1,"plugin diagnostic bounds");
        Check((string)values["last_service_provider"]=="unknown"&&(string)values["last_service_failure"]=="unknown"&&
            (int)values["last_service_http_status"]==0&&(int)values["last_service_failure_age_seconds"]==-1,"service diagnostic bounds");
        var cases=new[]{new DeepSeekException(429,privateValue,TranslationFailureKind.RequestInterval),
            new DeepSeekException(429,privateValue,TranslationFailureKind.QuotaExhausted),
            new DeepSeekException(429,privateValue,TranslationFailureKind.QuotaOrRateLimited,403),
            new DeepSeekException(401,privateValue),new DeepSeekException(402,privateValue),
            new DeepSeekException(0,privateValue),new DeepSeekException(503,privateValue)};
        var expectedFailures=new[]{"request_interval","quota_exhausted","access_or_rate_limit","invalid_key","insufficient_balance","connection_or_timeout","http_error"};
        var expectedStatus=new[]{0,0,403,401,402,0,503};
        for(int i=0;i<cases.Length;i++) {
            snapshot.LastServiceProvider=i<3?"mymemory":"deepseek";
            snapshot.LastServiceFailure=ServiceFailure(snapshot.LastServiceProvider,cases[i]);
            snapshot.LastServiceHttpStatus=cases[i].HttpStatus;
            json=Serialize(snapshot);values=new JavaScriptSerializer().Deserialize<Dictionary<string,object>>(json);
            Check(!json.Contains(privateValue)&&(string)values["last_service_failure"]==expectedFailures[i]&&
                (int)values["last_service_http_status"]==expectedStatus[i],"lost HTTP status or misclassified a synthetic failure");
        }
        foreach(string issue in PluginMessages.Keys) {
            string line="log: CBRETURN|"+issue+"|"+privateValue;
            snapshot.LastPluginIssue=PluginIssue(line,5);
            Check(snapshot.LastPluginIssue==issue&&!Serialize(snapshot).Contains(privateValue),"unsafe or lost plugin diagnostic");
        }
        Check(PluginIssue("CBRETURN|FEED_SEND_FAILED",0)=="FEED_SEND_FAILED"&&PluginIssue("CBRETURN|FEED_SEND_FAILED_EXTRA",0)==null&&
            PluginIssue("CBRETURN|REFRESH_FEED_UNAVAILABLE|state_wait|state=loading",0)==null&&PluginIssue("CBRETURN|REFRESH_FEED_UNAVAILABLE|state_opaque|state=unknown",0)==null&&
            PluginIssue("CBRETURN|CHAT6|CBRETURN|REFRESH_RETRY|",0)==null,"plugin issue parsing");
        snapshot.Provider="GOOGLE";snapshot.ServiceState="warning";snapshot.ComposeState="ready";snapshot.Received=400;snapshot.CacheHits=7;
        values=new JavaScriptSerializer().Deserialize<Dictionary<string,object>>(Serialize(snapshot));
        Check((string)values["provider"]=="google"&&(string)values["service_state"]=="warning"&&(string)values["compose_state"]=="ready"&&(int)values["cache_hits"]==7,"valid state lost");
        Check(Seconds(TimeSpan.FromMilliseconds(1))==1&&Seconds(TimeSpan.FromSeconds(-1))==0&&Seconds(TimeSpan.MaxValue)==Int32.MaxValue,"duration bounds");
        string directory=Path.Combine(Path.GetTempPath(),"lb-diagnostics-"+Guid.NewGuid().ToString("N"));
        Directory.CreateDirectory(directory);
        try {
            string file=Path.Combine(directory,"report.json");WriteReport(file,snapshot);
            Check(File.ReadAllText(file)==Serialize(snapshot)&&Directory.GetFiles(directory).Length==1,"first atomic export");
            File.WriteAllText(file,privateValue);WriteReport(file,snapshot);
            string[] backups=Directory.GetFiles(directory,"*.previous");
            Check(backups.Length==1&&File.ReadAllText(backups[0])==privateValue&&!File.ReadAllText(file).Contains(privateValue),"previous report not preserved");
            using(var locked=new FileStream(file,FileMode.Open,FileAccess.Read,FileShare.None)) {
                bool denied=false;try {WriteReport(file,snapshot);}catch(IOException) {denied=true;}
                Check(denied,"locked file replaced");
            }
            Check(Directory.GetFiles(directory,"*.new").Length==0&&File.ReadAllText(file)==Serialize(snapshot),"failed export left temporary bytes or damaged report");
            bool rejected=false;try {WriteReport(Path.Combine(directory,"not-json.txt"),snapshot);}catch(IOException) {rejected=true;}
            Check(rejected&&!File.Exists(Path.Combine(directory,"not-json.txt")),"arbitrary extension accepted");
        }finally {
            string root=Path.GetFullPath(Path.GetTempPath()).TrimEnd(Path.DirectorySeparatorChar)+Path.DirectorySeparatorChar;
            if(Path.GetFullPath(directory).StartsWith(root,StringComparison.OrdinalIgnoreCase)&&Path.GetFileName(directory).StartsWith("lb-diagnostics-",StringComparison.Ordinal))Directory.Delete(directory,true);
        }
        Console.WriteLine("PASS: fixed diagnostic schema, provider/state whitelists, bounded counts/durations, atomic JSON export, preserved original, locked-file failure cleanup; no chat, credentials, paths or network");
    }
}
}
