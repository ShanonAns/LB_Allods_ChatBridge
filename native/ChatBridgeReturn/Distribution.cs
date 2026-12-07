using System;
using System.Collections.Generic;
using System.IO;
using System.Reflection;
using System.Text;
using System.Xml;

[assembly: AssemblyTitle("LB_Allods_ChatBridge")]
[assembly: AssemblyDescription("图形化安装与聊天翻译助手，内置游戏插件。")]
[assembly: AssemblyProduct("LB_Allods_ChatBridge")]
[assembly: AssemblyVersion(ChatBridgeReturn.Distribution.Version+".0")]
[assembly: AssemblyFileVersion(ChatBridgeReturn.Distribution.Version+".0")]

namespace ChatBridgeReturn {
// The executable carries its own clean addon templates. Adjacent files and
// previous installations are never used as a source for a player's new setup.
public static class Distribution {
    public const string Version="1.5.1";
    public const string ProjectUrl="https://github.com/ShanonAns/LB_Allods_ChatBridge";
    public const string ResourcePrefix="ChatBridgeReturn.Addon.";
    public const int MaximumAddonFiles=512;
    static readonly string[] Required={"AddonDesc.(UIAddon).xdb","Initial.lua","ChatCapture.lua","Bridge.lua","MainForm.(WidgetForm).xdb","cbreturn-owned.txt"};
    static bool SafeName(string name) {
        return !String.IsNullOrEmpty(name)&&name.Length<=100&&name.IndexOfAny(new[]{'/', '\\', ':'})<0
            &&name!="."&&name!=".."&&Path.GetFileName(name)==name;
    }
    public static Dictionary<string,byte[]> ReadAddonFiles() {
        var result=new Dictionary<string,byte[]>(StringComparer.Ordinal);
        Assembly assembly=typeof(Distribution).Assembly;int total=0;
        foreach(string resource in assembly.GetManifestResourceNames()) {
            if(!resource.StartsWith(ResourcePrefix,StringComparison.Ordinal))continue;
            string name=resource.Substring(ResourcePrefix.Length);
            if(!SafeName(name)||result.ContainsKey(name))throw new IOException("内置插件资源名称异常，请重新获取安装程序。");
            using(Stream input=assembly.GetManifestResourceStream(resource))using(var output=new MemoryStream()) {
                if(input==null)throw new IOException("无法读取内置插件资源。");
                byte[] block=new byte[4096];int read;
                while((read=input.Read(block,0,block.Length))>0) {
                    output.Write(block,0,read);total+=read;
                    if(output.Length>262144||total>2097152)throw new IOException("内置插件资源过大。");
                }
                result.Add(name,output.ToArray());
            }
        }
        if(result.Count<8||result.Count>MaximumAddonFiles)throw new IOException("内置插件模板不完整，请重新获取安装程序。");
        foreach(string name in Required)if(!result.ContainsKey(name))throw new IOException("内置插件缺少文件："+name);
        return result;
    }
    public static void RunPackageTests() {
        Branding.VerifyResources();
        var files=ReadAddonFiles();
        string initial=Encoding.ASCII.GetString(files["Initial.lua"]).Replace("\r\n","\n");
        if(initial!="Global(\"CBReturnData\",{revision=\"empty\",capture=false,auto=false,provider=\"mymemory\",refreshSeconds=3,settingsRevision=0,channelRevision=0,observedChannels={},hiddenChannels={},rows={}})\n")
            throw new Exception("Embedded initial data is not the clean disabled template.");
        string marker=Encoding.UTF8.GetString(files["cbreturn-owned.txt"]);
        if(!marker.StartsWith("LB_Allods_ChatBridge "+Version+" ",StringComparison.Ordinal))throw new Exception("Embedded addon version mismatch.");
        foreach(var pair in files) {
            if(pair.Key.EndsWith(".lua",StringComparison.OrdinalIgnoreCase))
                foreach(byte value in pair.Value)if(value>127)throw new Exception("Embedded Lua is not ASCII-safe.");
            if(!pair.Key.EndsWith(".xdb",StringComparison.OrdinalIgnoreCase))continue;
            var settings=new XmlReaderSettings {DtdProcessing=DtdProcessing.Prohibit,XmlResolver=null};
            using(var stream=new MemoryStream(pair.Value))using(XmlReader reader=XmlReader.Create(stream,settings)) {
                while(reader.Read()) {
                    if(reader.NodeType!=XmlNodeType.Element)continue;
                    string href=reader.GetAttribute("href");
                    string asset=href==null?null:href.Split(new[]{'#'},2)[0];
                    if(asset!=null&&!asset.StartsWith("/",StringComparison.Ordinal)&&!files.ContainsKey(asset))
                        throw new Exception("Missing embedded XDB reference: "+href);
                }
            }
        }
        string bridge=Encoding.ASCII.GetString(files["Bridge.lua"]);
        if(bridge.IndexOf("local ADDON_VERSION=\""+Version+"\"",StringComparison.Ordinal)<0||bridge.Contains("__ADDON_VERSION__"))
            throw new Exception("Embedded display version mismatch.");
        string description=Encoding.UTF8.GetString(files["AddonDesc.(UIAddon).xdb"]);
        if(description.IndexOf("<version>"+Version+"</version>",StringComparison.Ordinal)<0)
            throw new Exception("Embedded descriptor version mismatch.");
        Console.WriteLine("PASS: "+files.Count+" embedded addon resources, clean private-data-free defaults, version, ASCII Lua and XDB references; no sidecar or cache required. Embedded wizard artwork matches Win32 executable icon.");
    }
}
}
