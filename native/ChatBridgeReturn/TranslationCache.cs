using System;
using System.Collections.Generic;

namespace ChatBridgeReturn {
// Incoming chat only. Values stay in this App instance's memory, never in
// preferences, a separate history file or the distribution. Keys deliberately
// preserve case and whitespace: a cache hit must not change the player's text.
public sealed class TranslationCache {
    public const int MaximumEntries=256;
    public static readonly TimeSpan MaximumAge=TimeSpan.FromMinutes(30);
    sealed class Entry {public string Key,Value;public DateTime ExpiresUtc;}
    readonly Dictionary<string,LinkedListNode<Entry>> entries=new Dictionary<string,LinkedListNode<Entry>>(StringComparer.Ordinal);
    readonly LinkedList<Entry> usage=new LinkedList<Entry>();
    readonly object gate=new object();
    readonly int capacity;readonly TimeSpan age;readonly Func<DateTime> utcNow;
    public TranslationCache():this(MaximumEntries,MaximumAge,delegate {return DateTime.UtcNow;}) {}
    internal TranslationCache(int capacity,TimeSpan age,Func<DateTime> utcNow) {
        if(capacity<1||capacity>MaximumEntries)throw new ArgumentOutOfRangeException("capacity");
        if(age<=TimeSpan.Zero||age>MaximumAge)throw new ArgumentOutOfRangeException("age");
        if(utcNow==null)throw new ArgumentNullException("utcNow");
        this.capacity=capacity;this.age=age;this.utcNow=utcNow;
    }
    static string Key(string provider,string input) {return "whole\n"+TranslationServices.NormalizeProvider(provider)+"\nincoming\n"+input;}
    // Segment entries are incoming MyMemory only. Bounded language tags cannot
    // inject key separators, and original text remains exact and unnormalized.
    static bool ValidLanguage(string language) {
        if(String.IsNullOrEmpty(language)||language.Length>16)return false;
        foreach(char letter in language)if(!(letter>='A'&&letter<='Z'||letter>='a'&&letter<='z'||letter=='-'))return false;
        return true;
    }
    static bool ValidSegmentLanguages(string source,string target) {return (source=="ru"||source=="en")&&ValidLanguage(target);}
    static string SegmentKey(string source,string target,string input) {return "segment\nmymemory\nincoming\n"+source+"\n"+target+"\n"+input;}
    static bool ValidInput(string input) {return !String.IsNullOrWhiteSpace(input)&&input.Length<=1500;}
    void Remove(LinkedListNode<Entry> node) {entries.Remove(node.Value.Key);usage.Remove(node);}
    void Prune(DateTime now) {
        var node=usage.First;
        while(node!=null) {var following=node.Next;if(now>=node.Value.ExpiresUtc)Remove(node);node=following;}
    }
    public int Count {get {lock(gate) {Prune(utcNow());return entries.Count;}}}
    public bool TryGet(string provider,string input,out string translated) {
        translated=null;if(!ValidInput(input))return false;
        return TryGetKey(Key(provider,input),out translated);
    }
    internal bool TryGetMyMemorySegment(string source,string target,string input,out string translated) {
        translated=null;if(!ValidSegmentLanguages(source,target)||!ValidInput(input))return false;
        return TryGetKey(SegmentKey(source,target,input),out translated);
    }
    bool TryGetKey(string key,out string translated) {
        translated=null;
        lock(gate) {
            LinkedListNode<Entry> node;if(!entries.TryGetValue(key,out node))return false;
            if(utcNow()>=node.Value.ExpiresUtc) {Remove(node);return false;}
            // Hits refresh LRU ordering, not the 30-minute validity deadline.
            usage.Remove(node);usage.AddLast(node);translated=node.Value.Value;return true;
        }
    }
    public bool Store(string provider,string input,string translated) {
        if(!ValidInput(input))return false;return StoreKey(Key(provider,input),translated);
    }
    internal bool StoreMyMemorySegment(string source,string target,string input,string translated) {
        if(!ValidSegmentLanguages(source,target)||!ValidInput(input))return false;
        return StoreKey(SegmentKey(source,target,input),translated);
    }
    bool StoreKey(string key,string translated) {
        if(String.IsNullOrWhiteSpace(translated)||translated.Length>2500)return false;
        lock(gate) {
            DateTime now=utcNow();Prune(now);
            LinkedListNode<Entry> previous;if(entries.TryGetValue(key,out previous))Remove(previous);
            while(entries.Count>=capacity)Remove(usage.First);
            var node=usage.AddLast(new Entry {Key=key,Value=translated,ExpiresUtc=now.Add(age)});entries.Add(key,node);return true;
        }
    }
    public void Clear() {lock(gate) {entries.Clear();usage.Clear();}}
    static void Check(bool condition,string message) {if(!condition)throw new InvalidOperationException("Translation cache: "+message);}
    public static void RunTests() {
        DateTime now=new DateTime(2026,11,30,0,0,0,DateTimeKind.Utc);string result;
        var cache=new TranslationCache(2,TimeSpan.FromMinutes(1),delegate {return now;});
        Check(!cache.TryGet("google","Hello",out result)&&result==null,"empty cache hit");
        Check(cache.Store("GOOGLE","Hello","你好"),"valid result not stored");
        Check(cache.TryGet("google","Hello",out result)&&result=="你好","provider normalization");
        Check(!cache.TryGet("mymemory","Hello",out result),"provider leaked");
        Check(!cache.TryGet("google","hello",out result)&&!cache.TryGet("google","Hello ",out result),"case/whitespace collapsed");
        Check(cache.Store("mymemory","Hello","您好")&&cache.Count==2,"separate provider key");
        Check(cache.TryGet("google","Hello",out result),"LRU hit missing");
        cache.Store("google","Wait here","在这里等");
        Check(cache.Count==2&&!cache.TryGet("mymemory","Hello",out result)&&cache.TryGet("google","Hello",out result),"LRU eviction");
        now=now.AddSeconds(59);Check(cache.TryGet("google","Hello",out result),"expired early");
        now=now.AddSeconds(1);Check(!cache.TryGet("google","Hello",out result)&&cache.Count==0,"expiry boundary/sliding lifetime");
        cache.Store("google","Hello","你好");cache.Store("google","Hello","您好");
        Check(cache.Count==1&&cache.TryGet("google","Hello",out result)&&result=="您好","replacement duplicated entry");
        Check(!cache.Store("google",null,"你好")&&!cache.Store("google"," ","你好")&&!cache.Store("google",new string('x',1501),"你好"),"unbounded input accepted");
        Check(!cache.Store("google","Hello",null)&&!cache.Store("google","Hello"," ")&&!cache.Store("google","Hello",new string('中',2501)),"empty/unbounded result accepted");
        cache.Clear();Check(cache.Count==0&&!cache.TryGet("google","Hello",out result),"clear retained data");
        var bounded=new TranslationCache();for(int i=0;i<MaximumEntries+20;i++)bounded.Store("google","Message "+i,"译文 "+i);
        Check(bounded.Count==MaximumEntries&&!bounded.TryGet("google","Message 0",out result),"default hard bound");bounded.Clear();
        cache.Clear();
        Check(cache.Store("mymemory","Exact chunk","完整译文")&&cache.StoreMyMemorySegment("en","zh-CN","Exact chunk","分段译文"),"whole/segment entries not stored");
        Check(cache.Count==2&&cache.TryGet("mymemory","Exact chunk",out result)&&result=="完整译文"&&cache.TryGetMyMemorySegment("en","zh-CN","Exact chunk",out result)&&result=="分段译文","whole/segment key collision");
        Check(!cache.TryGetMyMemorySegment("ru","zh-CN","Exact chunk",out result)&&!cache.TryGetMyMemorySegment("en","zh-TW","Exact chunk",out result),"segment language pair leaked");
        Check(!cache.TryGetMyMemorySegment("en","zh-CN","exact chunk",out result)&&!cache.TryGetMyMemorySegment("en","zh-CN","Exact chunk ",out result),"segment case/whitespace collapsed");
        cache.StoreMyMemorySegment("ru","zh-CN","Exact chunk","俄文分段");
        Check(cache.Count==2&&!cache.TryGet("mymemory","Exact chunk",out result)&&cache.TryGetMyMemorySegment("en","zh-CN","Exact chunk",out result),"whole/segment capacity or shared LRU failed");
        Check(cache.TryGetMyMemorySegment("ru","zh-CN","Exact chunk",out result),"Russian source entry lost before LRU refresh");
        cache.StoreMyMemorySegment("en","zh-TW","Exact chunk","繁體譯文");
        Check(cache.TryGetMyMemorySegment("ru","zh-CN","Exact chunk",out result)&&result=="俄文分段"&&cache.TryGetMyMemorySegment("en","zh-TW","Exact chunk",out result)&&result=="繁體譯文","source/target result isolation failed");
        now=now.AddSeconds(59);Check(cache.TryGetMyMemorySegment("ru","zh-CN","Exact chunk",out result),"segment expired early");
        now=now.AddSeconds(1);Check(cache.Count==0&&!cache.TryGetMyMemorySegment("ru","zh-CN","Exact chunk",out result),"segment TTL became sliding");
        Check(!cache.StoreMyMemorySegment("fr","zh-CN","Exact chunk","译文")&&!cache.StoreMyMemorySegment("en","zh-CN\nwhole","Exact chunk","译文")&&!cache.StoreMyMemorySegment("en",null,"Exact chunk","译文"),"unsafe segment language namespace accepted");
        Check(!cache.StoreMyMemorySegment("en","zh-CN"," ","译文")&&!cache.StoreMyMemorySegment("en","zh-CN","Exact chunk",null),"invalid segment data cached");
        cache.Store("google","Whole sentinel","完整哨兵");cache.StoreMyMemorySegment("en","zh-CN","Segment sentinel","分段哨兵");cache.Clear();
        Check(cache.Count==0&&!cache.TryGet("google","Whole sentinel",out result)&&!cache.TryGetMyMemorySegment("en","zh-CN","Segment sentinel",out result),"clear retained a whole/segment entry");
        for(int i=0;i<MaximumEntries+20;i++) {if(i%2==0)bounded.Store("google","Message "+i,"译文 "+i);else bounded.StoreMyMemorySegment("en","zh-CN","Message "+i,"分段 "+i);}
        Check(bounded.Count==MaximumEntries&&!bounded.TryGet("google","Message 0",out result)&&!bounded.TryGetMyMemorySegment("en","zh-CN","Message 1",out result),"mixed cache hard bound failed");bounded.Clear();
        Console.WriteLine("PASS: whole/segment namespaces and source/target isolation, shared capacity/LRU/fixed TTL/clear, exact segment text and safe language keys");
        Console.WriteLine("PASS: incoming-only memory cache, exact input/provider isolation, fixed TTL, LRU, replacement, length bounds and clear; no network/files/credentials");
    }
}
}
