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
    public int QueueDepth,QueueLimit,CacheEntries;
    public long Received,Translated,Retries,Failed,Dropped,ChineseSkipped,CacheHits;
}
public static class RuntimeDiagnostics {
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
            {"schema",1},{"app_version",Distribution.Version},
            {"provider",TranslationServices.NormalizeProvider(snapshot.Provider)},
            {"game_selected",snapshot.GameSelected},{"attached",snapshot.Attached},
            {"capture_enabled",snapshot.CaptureEnabled},{"connected",snapshot.Connected},
            {"busy",snapshot.Busy},{"uptime_seconds",Nonnegative(snapshot.UptimeSeconds)},
            {"heartbeat_age_seconds",Math.Max(-1,snapshot.HeartbeatAgeSeconds)},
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
        var snapshot=new DiagnosticsSnapshot {Provider=privateValue,ServiceState=privateValue,ComposeState=privateValue,
            CacheEntries=Int32.MaxValue,Received=-1,HeartbeatAgeSeconds=-90,RetryAfterSeconds=-1,RefreshSeconds=999};
        string json=Serialize(snapshot);
        var values=new JavaScriptSerializer().Deserialize<Dictionary<string,object>>(json);
        string[] keys={"schema","app_version","provider","game_selected","attached","capture_enabled","connected","busy","uptime_seconds","heartbeat_age_seconds","retry_after_seconds","refresh_seconds","queue_depth","queue_limit","received","translated","retries","failed","dropped","chinese_skipped","cache_entries","cache_hits","service_state","compose_state"};
        Check(values.Count==keys.Length&&!json.Contains(privateValue),"unexpected fields or private string");
        foreach(string key in keys)Check(values.ContainsKey(key),"missing allowlisted key: "+key);
        Check((string)values["provider"]==TranslationServices.DefaultProvider&&(string)values["service_state"]=="unknown"&&(string)values["compose_state"]=="unknown","string whitelist");
        Check((int)values["cache_entries"]==256&&(int)values["received"]==0&&(int)values["heartbeat_age_seconds"]==-1&&(int)values["retry_after_seconds"]==0&&(int)values["refresh_seconds"]==60,"numeric bounds");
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
