using System;
using System.IO;
using System.Security.Cryptography;
using System.Text;
using System.Web.Script.Serialization;

namespace ChatBridgeReturn {
public enum TranslationFailureKind { Unknown, RequestInterval, QuotaExhausted, QuotaOrRateLimited }
public sealed class DeepSeekException : IOException {
    // Status is the retry policy code. A local interval or a quota notice in
    // JSON can also have Status=429 without an HTTP 429 response.
    public readonly int Status,HttpStatus;public readonly TranslationFailureKind Kind;
    public DeepSeekException(int status,string message):this(status,message,TranslationFailureKind.Unknown,status) {}
    public DeepSeekException(int status,string message,TranslationFailureKind kind):this(status,message,kind,0) {}
    internal DeepSeekException(int status,string message,TranslationFailureKind kind,int httpStatus):base(message) {
        Status=status;Kind=kind;HttpStatus=httpStatus;
    }
}
public static class DeepSeekSettings {
    public const string Endpoint="https://api.deepseek.com/chat/completions";
    public const string Model="deepseek-flash";
    static readonly byte[] Entropy=Encoding.UTF8.GetBytes("LB_Allods_ChatBridge.DeepSeek.v1");
    public static bool ValidKey(string key) {if(String.IsNullOrWhiteSpace(key)||key.Length<12||key.Length>512)return false;foreach(char c in key)if(Char.IsWhiteSpace(c)||Char.IsControl(c))return false;return true;}
    public static string ReadKey(string file) {try {if(file==null||!File.Exists(file)||new FileInfo(file).Length>8192)return "";Bridge.Plain(Path.GetDirectoryName(file));if((File.GetAttributes(file)&FileAttributes.ReparsePoint)!=0)return "";return Encoding.UTF8.GetString(ProtectedData.Unprotect(File.ReadAllBytes(file),Entropy,DataProtectionScope.CurrentUser));}catch {return "";}}
    public static void StoreKey(string file,string key,bool remember) {
        if(file==null)return;Bridge.Plain(Path.GetDirectoryName(file));
        if(!remember||String.IsNullOrWhiteSpace(key)) {if(File.Exists(file))File.Delete(file);if(File.Exists(file+".previous"))File.Delete(file+".previous");return;}
        if(!ValidKey(key))throw new ArgumentException("请粘贴完整的 DeepSeek 密钥。");
        Directory.CreateDirectory(Path.GetDirectoryName(file));Bridge.AtomicBytes(file,ProtectedData.Protect(Encoding.UTF8.GetBytes(key),Entropy,DataProtectionScope.CurrentUser));
        if(File.Exists(file+".previous"))File.Delete(file+".previous");
    }
    public static string RequestBody(string input) {
        return new JavaScriptSerializer().Serialize(new {model=Model,messages=new[]{
            new {role="system",content=GameGlossary.SystemPrompt(input)},
            new {role="user",content=input}},thinking=new {type="disabled"},stream=false,max_tokens=1200});
    }
    public static string GameRequestBody(string input) {return GameRequestBody(input,"ru");}
    public static string GameRequestBody(string input,string targetLanguage) {
        return new JavaScriptSerializer().Serialize(new {model=Model,messages=new[]{
            new {role="system",content=TranslationServices.GamePrompt(targetLanguage)},
            new {role="user",content=input}},thinking=new {type="disabled"},stream=false,max_tokens=1200});
    }
    public static void RunTests() {
        if(ValidKey("")||ValidKey("has whitespace key")||!ValidKey("sk-offline-fixture-not-real"))throw new Exception("Key validation failed");
        if(Bridge.Translate("这是一句中文 NPC 对话。",Endpoint,Model,"").GetAwaiter().GetResult()!="这是一句中文 NPC 对话。")throw new Exception("Chinese requested translation");
        var body=new JavaScriptSerializer().DeserializeObject(RequestBody("offline fixture")) as System.Collections.Generic.Dictionary<string,object>;
        if((string)body["model"]!=Model||(bool)body["stream"]||((System.Collections.Generic.Dictionary<string,object>)body["thinking"])["type"].ToString()!="disabled")throw new Exception("DeepSeek request settings failed");
        var gameBody=new JavaScriptSerializer().DeserializeObject(GameRequestBody("你好，队伍在哪？")) as System.Collections.Generic.Dictionary<string,object>;
        var gameMessages=(object[])gameBody["messages"];
        if((string)gameBody["model"]!=Model||(bool)gameBody["stream"]||((System.Collections.Generic.Dictionary<string,object>)gameBody["thinking"])["type"].ToString()!="disabled"||((System.Collections.Generic.Dictionary<string,object>)gameMessages[0])["content"].ToString()!=TranslationServices.GameSystemPrompt||((System.Collections.Generic.Dictionary<string,object>)gameMessages[1])["content"].ToString()!="你好，队伍在哪？")throw new Exception("DeepSeek outgoing request settings failed");
        foreach(string language in new[]{"ru","en"}) {
            var targetBody=new JavaScriptSerializer().DeserializeObject(GameRequestBody("你好",language)) as System.Collections.Generic.Dictionary<string,object>;
            var targetMessages=(object[])targetBody["messages"];
            if(((System.Collections.Generic.Dictionary<string,object>)targetMessages[0])["content"].ToString()!=TranslationServices.GamePrompt(language)||(string)targetBody["model"]!=Model||(bool)targetBody["stream"]||((System.Collections.Generic.Dictionary<string,object>)targetBody["thinking"])["type"].ToString()!="disabled")throw new Exception("DeepSeek selected target prompt/settings failed");
            using(var cancellation=new System.Threading.CancellationTokenSource()) {cancellation.Cancel();bool rejected=false;try {Bridge.TranslateToGame("你好",Endpoint,Model,"sk-offline-fixture-not-real",language,cancellation.Token).GetAwaiter().GetResult();}catch(OperationCanceledException) {rejected=true;}if(!rejected)throw new Exception("Cancelled DeepSeek draft attempted HTTP");}
        }
        bool invalidLanguage=false;try {Bridge.TranslateToGame("你好",Endpoint,Model,"sk-offline-fixture-not-real","fr",System.Threading.CancellationToken.None).GetAwaiter().GetResult();}catch(ArgumentException) {invalidLanguage=true;}if(!invalidLanguage)throw new Exception("DeepSeek invalid target attempted HTTP");
        string dir=Path.Combine(Path.GetTempPath(),"lb-credentials-fixture-"+Guid.NewGuid().ToString("N")),file=Path.Combine(dir,"key.bin");
        try {StoreKey(file,"sk-offline-fixture-not-real",true);if(ReadKey(file)!="sk-offline-fixture-not-real"||Encoding.UTF8.GetString(File.ReadAllBytes(file)).Contains("sk-offline"))throw new Exception("Encrypted key roundtrip failed");StoreKey(file,"",false);if(File.Exists(file))throw new Exception("Forget key failed");}
        finally {if(Directory.Exists(dir)&&Path.GetFileName(dir).StartsWith("lb-credentials-fixture-",StringComparison.Ordinal))Directory.Delete(dir,true);}
        Console.WriteLine("PASS: fixed official DeepSeek endpoint/model, non-thinking request, key validation, current-user encrypted key storage/forget; no network");
    }
}
}
