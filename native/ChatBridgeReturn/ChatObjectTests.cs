using System;
using System.Collections.Generic;
using System.IO;
using System.Text;
using System.Threading.Tasks;

namespace ChatBridgeReturn {
public static class ChatObjectTests {
    const string Item="【物品：印戒 战争遗产】",Second="【物品：第二件装备】",Green="FF00E526",Blue="FF2080FF";
    static void Check(bool condition,string message) {if(!condition)throw new InvalidOperationException("Object fixture: "+message);}
    static ChatObjectSpan Span(string text,string value,string color,int after=0) {int at=text.IndexOf(value,after,StringComparison.Ordinal);Check(at>=0,"fixture object missing");return new ChatObjectSpan{Start=at,Length=value.Length,Color=color};}
    static Row WithObjects(string text,params ChatObjectSpan[] spans) {return new Row{original=text,objects=ChatObjects.Encode(text,spans),who="Fixture",channel=-17,automatic=true};}
    static string Wire(Row row,int sequence=1) {return "CBRETURN|CHAT3|fixture-1|"+sequence+"|"+row.channel+"|"+Bridge.Hex(row.who)+"|"+Bridge.Hex(row.original)+"|"+row.objects;}
    static void Invalid(string text,string metadata) {List<ChatObjectSpan> spans;Check(!ChatObjects.TryRead(text,metadata,out spans),"invalid metadata accepted: "+metadata);}
    static string Translate(Row row,Func<string,Task<string>> callback) {ChatObjects.Translate(row,callback).GetAwaiter().GetResult();return row.chinese;}
    static void Parsing() {
        string text="中П hi "+Item+" / "+Second+" end";var first=Span(text,Item,Green);var second=Span(text,Second,Blue);
        Row row=WithObjects(text,first,second);List<ChatObjectSpan> spans;
        Check(ChatObjects.TryRead(text,row.objects,out spans)&&spans.Count==2,"valid metadata rejected");
        Check(spans[0].Start==first.Start&&spans[0].Length==Item.Length&&spans[0].Value==Item&&spans[0].Color==Green,"CP936 byte position was confused with UTF16 position");
        Check(spans[1].Start==second.Start&&spans[1].Value==Second&&spans[1].Color==Blue,"second object order or color lost");
        Check(ChatObjects.Encode(text,spans)==row.objects,"metadata roundtrip changed positions");
        Check(ChatObjects.TryRead(text,row.objects.ToLowerInvariant(),out spans)&&spans[0].Color==Green,"hex color case rejected");
        Check(ChatObjects.TryRead(text,null,out spans)&&spans.Count==0&&ChatObjects.TryRead(text,"",out spans),"legacy empty metadata rejected");
        int bytes=Bridge.GameDraftEncoding.GetByteCount(Item);
        foreach(string bad in new[]{"0,"+bytes+","+Green,"1,0,"+Green,"9999,"+bytes+","+Green,"1,9999,"+Green,"1,"+bytes+",FF123456","1,"+bytes+",FF00E52","1,"+bytes+",FF00E526x"," 1,"+bytes+","+Green,"1,"+bytes+","+Green+";",new String('1',1025)})Invalid(Item,bad);
        Invalid(text,row.objects+";"+row.objects.Split(';')[0]);
        Invalid("not an item","1,11,"+Green);Invalid(null,"1,1,"+Green);
        Invalid("中"+Item,"2,"+bytes+","+Green);
        Invalid("中"+Item,"3,"+(bytes-1)+","+Green);
        Invalid("🙂"+Item,"1,"+bytes+","+Green);
        Row neutral=WithObjects(Item,Span(Item,Item,"00000000"));Check(ChatObjects.TryRead(Item,neutral.objects,out spans)&&spans[0].Color=="00000000","unknown quality fallback rejected");
        var many=new StringBuilder();var manySpans=new List<ChatObjectSpan>();
        for(int i=0;i<32;i++) {manySpans.Add(new ChatObjectSpan{Start=many.Length,Length=Item.Length,Color=i%2==0?Green:Blue});many.Append(Item);}
        string metadata=ChatObjects.Encode(many.ToString(),manySpans);Check(ChatObjects.TryRead(many.ToString(),metadata,out spans)&&spans.Count==32,"32 object boundary rejected");
        manySpans.Add(new ChatObjectSpan{Start=many.Length,Length=Item.Length,Color=Green});many.Append(Item);Invalid(many.ToString(),ChatObjects.Encode(many.ToString(),manySpans));
    }
    static void Translation() {
        int calls=0;Func<string,Task<string>> never=delegate(string value) {calls++;throw new InvalidOperationException("unexpected translation callback: "+value);};
        foreach(string tail in new[]{"","  "," 123 "," x3"," 100g"," 10к"}) {
            string text=Item+tail;Row local=WithObjects(text,Span(text,Item,Green));
            Check(ChatObjects.CanCompleteLocally(local,delegate(string value) {throw new InvalidOperationException("object/count reached local lookup");}),"object/count message was considered remote");
            Check(Translate(local,never)==text&&local.translatedObjects==local.objects,"object/count or whitespace changed");
        }
        Check(calls==0,"pure object used translation service");
        var ordinary=new Row{original=" hi guys "};
        Check(ChatObjects.CanCompleteLocally(ordinary,delegate(string value) {return value==" hi guys ";}),"ordinary exact whitespace cache key was trimmed");
        Check(!ChatObjects.CanCompleteLocally(ordinary,delegate(string value) {return value=="hi guys";}),"ordinary whitespace-distinct input incorrectly bypassed cooldown as cached");
        string source="  hi guys "+Item+"  ";Row row=WithObjects(source,Span(source,Item,Green));
        Check(!ChatObjects.CanCompleteLocally(row,delegate(string value) {Check(value=="hi guys","local probe included object or whitespace");return false;}),"unknown English body considered local");
        Check(ChatObjects.CanCompleteLocally(row,delegate(string value) {return value=="hi guys";}),"cached/glossary body was not local");
        string translated=Translate(row,delegate(string value) {calls++;Check(value=="hi guys","equipment name sent for translation");return Task.FromResult("你们好");});
        Check(calls==1&&translated=="  你们好 "+Item+"  ","short English/equipment translation or whitespace lost");
        List<ChatObjectSpan> spans=ChatObjects.Read(row.chinese,row.translatedObjects);Check(spans.Count==1&&spans[0].Value==Item&&spans[0].Color==Green&&spans[0].Start==6,"translated object offset/color wrong");
        source="sell "+Item+" and "+Second+" please";row=WithObjects(source,Span(source,Item,Green),Span(source,Second,Blue));
        var inputs=new List<string>();translated=Translate(row,delegate(string value) {inputs.Add(value);return Task.FromResult(value=="sell"?"出售":value=="and"?"和":"谢谢");});
        Check(String.Join("|",inputs.ToArray())=="sell|and|please"&&translated=="出售 "+Item+" 和 "+Second+" 谢谢","multiple object prose positions changed");
        spans=ChatObjects.Read(translated,row.translatedObjects);Check(spans.Count==2&&spans[0].Color==Green&&spans[1].Color==Blue&&spans[0].Value==Item&&spans[1].Value==Second,"distinct qualities merged during translation");
        source=Item+" "+Item;row=WithObjects(source,Span(source,Item,Green),Span(source,Item,Blue,Item.Length));Translate(row,never);spans=ChatObjects.Read(row.chinese,row.translatedObjects);Check(spans.Count==2&&spans[0].Color==Green&&spans[1].Color==Blue,"same named items lost individual colors");
        source="出售 "+Item+"，谢谢";row=WithObjects(source,Span(source,Item,Green));Check(Translate(row,never)==source,"Chinese equipment body unnecessarily translated");
        var oversized=WithObjects("hello "+Item,Span("hello "+Item,Item,Green));bool rejected=false;try {Translate(oversized,delegate(string value) {return Task.FromResult(new String('中',2500));});}catch(IOException) {rejected=true;}Check(rejected,"aggregate object/prose output exceeded 2500 characters");
    }
    static void ProtocolAndSlices() {
        string text="hi guys "+Item;Row row=WithObjects(text,Span(text,Item,Green));CaptureEvent capture;
        Check(CaptureProtocol.TryRead(Wire(row),out capture)&&capture.Id=="fixture-1:1"&&capture.Channel==-17&&capture.Row.objects==row.objects&&capture.Row.original==text&&capture.Row.automatic,"CHAT3 payload or signed channel lost");
        var buffer=new ChatBuffer();buffer.Observe(capture,true);Check(buffer.Count==1&&buffer.ChineseSkipped==0&&buffer.Take().objects==row.objects,"equipment row filtered or metadata dropped");
        row=WithObjects(Item,Span(Item,Item,Green));Check(CaptureProtocol.TryRead(Wire(row,2),out capture),"object only CHAT3 rejected");buffer.Observe(capture,true);Row queued=buffer.Take();Check(queued!=null&&queued.original==Item&&ChatObjects.CanCompleteLocally(queued,delegate {return false;}),"pure equipment row disappeared");
        Check(!CaptureProtocol.TryRead(Wire(row,3).Replace(row.objects,"1,1,"+Green),out capture),"bad CHAT3 metadata accepted");
        Check(!CaptureProtocol.TryRead(Wire(row,3)+";",out capture)&&!CaptureProtocol.TryRead(null,out capture),"malformed CHAT3 framing accepted");
        Check(CaptureProtocol.TryRead("CBRETURN|CHAT2|legacy-1|1|77||"+Bridge.Hex("hello"),out capture)&&String.IsNullOrEmpty(capture.Row.objects),"CHAT2 compatibility lost");
        foreach(int prefix in new[]{0,1499,1500,1501}) {
            text=new String('a',prefix)+Item+" tail "+new String('b',1501);row=WithObjects(text,Span(text,Item,Green));buffer=new ChatBuffer();buffer.Observe(new CaptureEvent{Channel=row.channel,Row=row},true);var joined=new StringBuilder();int objectCount=0;
            while((queued=buffer.Take())!=null) {Check(queued.original.Length>0&&queued.original.Length<=1500,"ordinary object split exceeded row bound");var spans=ChatObjects.Read(queued.original,queued.objects);objectCount+=spans.Count;foreach(var span in spans)Check(span.Value==Item&&span.Color==Green,"object was cut at 1500 boundary");joined.Append(queued.original);}
            Check(joined.ToString()==text&&objectCount==1,"1500 boundary lost/repeated object or prose");
        }
        text="【物品："+new String('中',1500)+"】";row=WithObjects(text,Span(text,text,Green));buffer=new ChatBuffer();buffer.Observe(new CaptureEvent{Channel=row.channel,Row=row},true);queued=buffer.Take();Check(queued!=null&&queued.original==text&&buffer.Take()==null,"single oversized object was cut or lost");Check(Translate(queued,delegate(string value) {throw new InvalidOperationException("oversized object sent online");})==text,"oversized local object was not preserved");
    }
    static void Persistence() {
        string root=Path.Combine(Path.GetTempPath(),"lb-objects-"+Guid.NewGuid().ToString("N"));
        try {
            Directory.CreateDirectory(Bridge.Addon(root));File.WriteAllText(Path.Combine(Bridge.Addon(root),"cbreturn-owned.txt"),Bridge.Folder+" object fixture");
            string text="hi guys "+Item;Row row=WithObjects(text,Span(text,Item,Green));Translate(row,delegate {return Task.FromResult("你们好");});row.order=9;
            Bridge.Publish(root,new[]{row},true,true);var read=Bridge.ReadRows(root);Check(read.Count==1&&read[0].original==row.original&&read[0].chinese==row.chinese&&read[0].objects==row.objects&&read[0].translatedObjects==row.translatedObjects&&read[0].channel==row.channel&&read[0].order==9,"published history lost object metadata");
            Check(ChatObjects.Read(read[0].chinese,read[0].translatedObjects)[0].Color==Green,"persisted quality changed");
        }finally {if(Directory.Exists(root))Directory.Delete(root,true);}
    }
    public static void Run() {Parsing();Translation();ProtocolAndSlices();Persistence();Console.WriteLine("PASS: CHAT3 CP936 ranges, strict metadata/32-object limits, no-network equipment/counts, short English and distinct qualities, whitespace, object-safe 1500 slicing, local oversized object, translated offsets and persisted history");}
}
}
