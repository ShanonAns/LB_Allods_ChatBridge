using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.IO;
using Microsoft.Win32;

namespace ChatBridgeReturn {
// Best-effort local discovery only. A candidate is never accepted until Bridge.Root
// verifies the game executable and required data directory.
public static class GameDiscovery {
    static readonly string[] GameNames={"Аллоды Онлайн","Allods Online","Allods","Аллоды"};
    static readonly string[] GameParents={"VK Play","VKPlay","Games","GameCenter","MyGames","MY.GAMES","Games\\MailRu","Games\\VK Play","Games\\MY.GAMES"};

    // Accept a selected root folder, its bin folder, or the AOgame.exe file.
    // Invalid, inaccessible, linked, UNC, and mapped-network locations return null.
    public static string NormalizeCandidate(string candidate) {
        if(String.IsNullOrWhiteSpace(candidate)||candidate.Length>32767)return null;
        try {
            string value=Environment.ExpandEnvironmentVariables(candidate.Trim().Trim('"'));
            if(value.StartsWith(@"\\",StringComparison.Ordinal)||value.IndexOf('\0')>=0)return null;
            value=Path.GetFullPath(value);
            string driveRoot=Path.GetPathRoot(value);
            if(String.IsNullOrEmpty(driveRoot))return null;
            if(new DriveInfo(driveRoot).DriveType==DriveType.Network)return null;
            try {return Bridge.Root(value);}catch {}
            string leaf=Path.GetFileName(value.TrimEnd(Path.DirectorySeparatorChar,Path.AltDirectorySeparatorChar));
            if(String.Equals(leaf,"AOgame.exe",StringComparison.OrdinalIgnoreCase))value=Path.GetDirectoryName(value);
            if(String.Equals(Path.GetFileName(value.TrimEnd(Path.DirectorySeparatorChar,Path.AltDirectorySeparatorChar)),"bin",StringComparison.OrdinalIgnoreCase))value=Path.GetDirectoryName(value.TrimEnd(Path.DirectorySeparatorChar,Path.AltDirectorySeparatorChar));
            return Bridge.Root(value);
        } catch {return null;}
    }

    // Kept independent of discovery sources so the path rules can be regression
    // tested without inspecting a user's processes, registry, or installed games.
    internal static List<string> NormalizeCandidates(IEnumerable<string> candidates) {
        var result=new List<string>();var seen=new HashSet<string>(StringComparer.OrdinalIgnoreCase);
        if(candidates==null)return result;
        foreach(string candidate in candidates) {
            string root=NormalizeCandidate(candidate);
            if(root!=null&&seen.Add(root))result.Add(root);
        }
        return result;
    }

    public static List<string> FindCandidates(string rememberedRoot) {
        var result=new List<string>();var seen=new HashSet<string>(StringComparer.OrdinalIgnoreCase);
        AddGroup(result,seen,new[]{rememberedRoot},false);
        AddGroup(result,seen,RunningGameLocations(),true);
        AddGroup(result,seen,NearbyLocations(),true);
        AddGroup(result,seen,RegistryLocations(),true);
        AddGroup(result,seen,CommonLocations(),true);
        return result;
    }

    static void AddGroup(List<string> result,HashSet<string> seen,IEnumerable<string> candidates,bool sort) {
        var roots=NormalizeCandidates(candidates);
        if(sort)roots.Sort(StringComparer.OrdinalIgnoreCase);
        foreach(string root in roots)if(seen.Add(root))result.Add(root);
    }

    static List<string> RunningGameLocations() {
        var result=new List<string>();
        try {
            foreach(Process process in Process.GetProcessesByName("AOgame")) {
                using(process)try {result.Add(process.MainModule.FileName);}catch {}
            }
        }catch {}
        return result;
    }

    static List<string> NearbyLocations() {
        var result=new List<string>();
        try {
            var directory=new DirectoryInfo(AppDomain.CurrentDomain.BaseDirectory);
            for(int level=0;directory!=null&&level<3;level++,directory=directory.Parent) {
                result.Add(directory.FullName);
                AddChildren(result,directory.FullName,false);
            }
        }catch {}
        return result;
    }

    static void AddChildren(List<string> result,string parent,bool includeLaunchers) {
        if(String.IsNullOrWhiteSpace(parent))return;
        try {
            result.Add(parent);
            foreach(string name in GameNames)result.Add(Path.Combine(parent,name));
            if(includeLaunchers)foreach(string folder in GameParents)foreach(string name in GameNames)result.Add(Path.Combine(parent,folder,name));
        }catch {}
    }

    static List<string> CommonLocations() {
        var result=new List<string>();
        foreach(Environment.SpecialFolder folder in new[]{Environment.SpecialFolder.ProgramFiles,Environment.SpecialFolder.ProgramFilesX86,Environment.SpecialFolder.CommonProgramFiles,Environment.SpecialFolder.LocalApplicationData}) {
            try {AddChildren(result,Environment.GetFolderPath(folder),true);}catch {}
        }
        try {
            string publicFolder=Environment.GetEnvironmentVariable("PUBLIC");
            if(!String.IsNullOrEmpty(publicFolder))AddChildren(result,Path.Combine(publicFolder,"Games"),true);
        }catch {}
        try {
            foreach(DriveInfo drive in DriveInfo.GetDrives()) {
                try {
                    // Do not probe removable media or network shares.
                    if(drive.DriveType==DriveType.Fixed&&drive.IsReady)AddChildren(result,drive.RootDirectory.FullName,true);
                }catch {}
            }
        }catch {}
        return result;
    }

    static bool RelevantProduct(string text) {
        if(String.IsNullOrEmpty(text))return false;
        foreach(string word in new[]{"allods","аллод","巫师之怒","vk play","vkplay","gamecenter","my.games"})
            if(text.IndexOf(word,StringComparison.OrdinalIgnoreCase)>=0)return true;
        return false;
    }

    static string RegistryPath(string raw) {
        if(String.IsNullOrWhiteSpace(raw))return null;
        string value=Environment.ExpandEnvironmentVariables(raw.Trim());
        if(value.StartsWith("\"",StringComparison.Ordinal)) {
            int close=value.IndexOf('"',1);
            return close>1?value.Substring(1,close-1):null;
        }
        int exe=value.IndexOf(".exe",StringComparison.OrdinalIgnoreCase);
        if(exe>=0)value=value.Substring(0,exe+4);
        return value.Trim();
    }

    static List<string> RegistryLocations() {
        var result=new List<string>();
        foreach(RegistryHive hive in new[]{RegistryHive.CurrentUser,RegistryHive.LocalMachine})
        foreach(RegistryView view in new[]{RegistryView.Registry64,RegistryView.Registry32}) {
            try {
                using(RegistryKey basis=RegistryKey.OpenBaseKey(hive,view))
                using(RegistryKey uninstall=basis.OpenSubKey(@"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall",false)) {
                    if(uninstall==null)continue;
                    string[] names=uninstall.GetSubKeyNames();Array.Sort(names,StringComparer.OrdinalIgnoreCase);
                    for(int index=0;index<names.Length&&index<2048;index++) {
                        try {
                            using(RegistryKey entry=uninstall.OpenSubKey(names[index],false)) {
                                if(entry==null)continue;
                                string title=entry.GetValue("DisplayName") as string;
                                if(!RelevantProduct(title)&&!RelevantProduct(names[index]))continue;
                                foreach(string field in new[]{"InstallLocation","InstallPath","GamePath","DisplayIcon","UninstallString"}) {
                                    string value=RegistryPath(entry.GetValue(field) as string);
                                    if(String.IsNullOrWhiteSpace(value))continue;
                                    result.Add(value);
                                    try {
                                        string directory=String.Equals(Path.GetExtension(value),".exe",StringComparison.OrdinalIgnoreCase)?Path.GetDirectoryName(value):value;
                                        AddChildren(result,directory,true);
                                    }catch {}
                                }
                            }
                        }catch {}
                    }
                }
            }catch {}
        }
        return result;
    }
}

public static class DiscoveryTests {
    static void Require(bool condition,string message) {if(!condition)throw new Exception("Discovery test failed: "+message);}
    public static void Run() {
        string temporary=Path.Combine(Path.GetTempPath(),"cb-discovery-"+Guid.NewGuid().ToString("N"));
        Directory.CreateDirectory(temporary);
        try {
            string root=Path.Combine(temporary,"Аллоды Online fixture");
            Directory.CreateDirectory(Path.Combine(root,"bin"));Directory.CreateDirectory(Path.Combine(root,"data","Mods","Docs"));
            File.WriteAllBytes(Path.Combine(root,"bin","AOgame.exe"),new byte[]{0});
            File.WriteAllBytes(Path.Combine(root,"data","Mods","Docs","ModdingDocuments.zip"),new byte[]{0});
            string expected=Bridge.Root(root);
            Require(GameDiscovery.NormalizeCandidate(root)==expected,"root folder");
            Require(GameDiscovery.NormalizeCandidate(root+Path.DirectorySeparatorChar)==expected,"root trailing separator");
            Require(GameDiscovery.NormalizeCandidate(Path.Combine(root,"bin"))==expected,"bin folder");
            Require(GameDiscovery.NormalizeCandidate(Path.Combine(root,"bin","AOgame.exe"))==expected,"game executable");
            Require(GameDiscovery.NormalizeCandidate("\""+Path.Combine(root,"bin","AOgame.exe")+"\"")==expected,"quoted executable");
            Require(GameDiscovery.NormalizeCandidate(null)==null&&GameDiscovery.NormalizeCandidate("   ")==null,"empty input");
            Require(GameDiscovery.NormalizeCandidate(Path.Combine(temporary,"missing"))==null,"invalid game folder");
            Require(GameDiscovery.NormalizeCandidate(@"\\unavailable-server\share\Allods Online")==null,"network path rejection");
            var unique=GameDiscovery.NormalizeCandidates(new[]{root,Path.Combine(root,"bin"),root.ToUpperInvariant(),Path.Combine(temporary,"missing"),Path.Combine(root,"bin","AOgame.exe")});
            Require(unique.Count==1&&unique[0]==expected,"normalization and case-insensitive deduplication");
            string second=Path.Combine(temporary,"Second fixture");Directory.CreateDirectory(Path.Combine(second,"bin"));Directory.CreateDirectory(Path.Combine(second,"data","Mods","Docs"));
            File.WriteAllBytes(Path.Combine(second,"bin","AOgame.exe"),new byte[]{0});File.WriteAllBytes(Path.Combine(second,"data","Mods","Docs","ModdingDocuments.zip"),new byte[]{0});
            unique=GameDiscovery.NormalizeCandidates(new[]{second,root,second});
            Require(unique.Count==2&&unique[0]==Bridge.Root(second)&&unique[1]==expected,"candidate priority is preserved");
            File.Delete(Path.Combine(root,"bin","AOgame.exe"));
            Require(GameDiscovery.NormalizeCandidate(root)==null,"incomplete game folder");
            Console.WriteLine("PASS: local discovery normalization, root/bin/exe, Unicode/spaces, invalid and network paths, deduplication, priority; isolated fixtures only");
        } finally {
            // Only this explicitly created fixture subtree is removed.
            string full=Path.GetFullPath(temporary);string parent=Path.GetFullPath(Path.GetTempPath()).TrimEnd(Path.DirectorySeparatorChar)+Path.DirectorySeparatorChar;
            if(full.StartsWith(parent,StringComparison.OrdinalIgnoreCase)&&Path.GetFileName(full).StartsWith("cb-discovery-",StringComparison.Ordinal))Directory.Delete(full,true);
        }
    }
}
}
