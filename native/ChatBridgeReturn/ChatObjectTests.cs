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
    static ChatObjectSpan Interactive(string text,string value,long itemId,int after=0) {
        var span=Span(text,value,Green,after);span.ItemId=itemId;span.CapturedWorldMs=ChatObjects.MaximumSafeInteger;span.CapturedPlayMs=ChatObjects.MaximumSafeInteger-42;span.HasInteractionMetadata=true;return span;
    }
    static void Identity(ChatObjectSpan span,long itemId,string message) {
        Check(span.ItemId==itemId&&span.CapturedWorldMs==ChatObjects.MaximumSafeInteger&&span.CapturedPlayMs==ChatObjects.MaximumSafeInteger-42&&span.HasInteractionMetadata,message);
    }
    static string Wire4(Row row,int sequence=1) {return Wire(row,sequence).Replace("|CHAT3|","|CHAT4|");}
    static void InteractionParsing() {
        long maximum=ChatObjects.MaximumSafeInteger;string text=Item+" "+Item;Row row=WithObjects(text,Interactive(text,Item,maximum),Interactive(text,Item,maximum-1,Item.Length));
        var spans=ChatObjects.Read(text,row.objects);Check(spans.Count==2&&spans[0].Color==Green&&spans[1].Color==Green,"same-name/color instances collapsed");
        Identity(spans[0],maximum,"largest safe identity lost precision");Identity(spans[1],maximum-1,"adjacent large identities merged");Check(ChatObjects.Encode(text,spans)==row.objects,"six-field roundtrip changed metadata");
        Row legacy=WithObjects(Item,Span(Item,Item,Green));var old=ChatObjects.Read(Item,legacy.objects)[0];Check(!old.HasInteractionMetadata&&old.ItemId==0&&old.CapturedWorldMs==0&&old.CapturedPlayMs==0&&ChatObjects.Encode(Item,new[]{old})==legacy.objects,"legacy object gained interaction metadata");
        var zero=Span(Item,Item,Green);zero.HasInteractionMetadata=true;Row display=WithObjects(Item,zero);var displaySpan=ChatObjects.Read(Item,display.objects)[0];
        Check(display.objects.EndsWith(",0,0,0",StringComparison.Ordinal)&&displaySpan.HasInteractionMetadata&&displaySpan.ItemId==0&&ChatObjects.Encode(Item,new[]{displaySpan})==display.objects,"CHAT4 display-only stamp was lost");
        int bytes=Bridge.GameDraftEncoding.GetByteCount(Item);string prefix="1,"+bytes+","+Green+",";
        foreach(string bad in new[]{"0,1,0","0,0,1","0,2,1","1,1,2","-1,2,1","+1,2,1","1,-2,0","1,2,-1","1,2.0,0","1,2e3,0","01,2,0","1,02,0","1,2,00","1, 2,0","١,2,0","9007199254740992,2,0","1,9007199254740992,0","1,9007199254740992,9007199254740992","1,999999999999999999999,0","1","1,2","1,2,0,0"})Invalid(Item,prefix+bad);
        Invalid(Item,"01,"+bytes+","+Green);Invalid(Item,"1,0"+bytes+","+Green);Invalid(Item,new String('1',ChatObjects.MaximumMetadataLength+1));
        string achievement="【成就：测试成就】";int achievementBytes=Bridge.GameDraftEncoding.GetByteCount(achievement);Invalid(achievement,"1,"+achievementBytes+","+Green+",1,2,1");
        List<ChatObjectSpan> read;Check(ChatObjects.TryRead(achievement,"1,"+achievementBytes+","+Green+",0,0,0",out read)&&read[0].ItemId==0,"display-only achievement rejected");
        Check(ChatObjects.TryRead(Item,prefix+"1,0,0",out read)&&read[0].ItemId==1,"initial zero clock stamp was rejected");
        var many=new StringBuilder();var maximumSpans=new List<ChatObjectSpan>();for(int i=0;i<32;i++) {maximumSpans.Add(Interactive(Item,Item,maximum-i));maximumSpans[i].Start=many.Length;many.Append(Item);}
        row=WithObjects(many.ToString(),maximumSpans.ToArray());Check(row.objects.Length>1024&&row.objects.Length<=ChatObjects.MaximumMetadataLength&&ChatObjects.TryRead(row.original,row.objects,out read)&&read.Count==32,"32 longest interaction stamps exceeded metadata envelope");
        for(int i=0;i<read.Count;i++)Identity(read[i],maximum-i,"32-object identity or clock precision changed");
    }
    static void Translation() {
        int calls=0;Func<string,Task<string>> never=delegate(string value) {calls++;throw new InvalidOperationException("unexpected translation callback: "+value);};
        foreach(string tail in new[]{"","  "," 123 "," x3"," 100g"," 10к"}) {
            string text=Item+tail;Row local=WithObjects(text,Span(text,Item,Green));
            Check(ChatObjects.CanCompleteLocally(local,delegate(string value) {throw new InvalidOperationException("object/count reached local lookup");}),"object/count message was considered remote");
            Check(Translate(local,never)==text&&local.translatedObjects==local.objects,"object/count or whitespace changed");
        }
        Check(calls==0,"pure object used translation service");
        string foreignItem="【物品：ΕΛΛΑΔΑ カタナ】",foreignText="hello "+foreignItem;
        var protectedItem=WithObjects(foreignText,Span(foreignText,foreignItem,Blue));
        Check(!ChatObjects.CanCompleteLocally(protectedItem,delegate {return false;}),"foreign item name suppressed English prose");
        int protectedCalls=0;Check(Translate(protectedItem,delegate(string value) {protectedCalls++;Check(value=="hello","foreign item leaked into source gate/provider");return Task.FromResult("你好");})=="你好 "+foreignItem&&protectedCalls==1,"foreign item language changed protected prose translation");
        Check(ChatObjects.Read(protectedItem.chinese,protectedItem.translatedObjects)[0].Color==Blue,"source gate changed protected item color");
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
        var buffer=new ChatBuffer();buffer.Observe(capture,true);Check(buffer.Count==1&&buffer.ReadyCount==1&&buffer.ReadyRows()[0].translationState=="pending"&&buffer.ChineseSkipped==0&&buffer.Take().objects==row.objects,"equipment row filtered or metadata dropped");buffer.CompleteReady(buffer.ReadyCount);
        row=WithObjects(Item,Span(Item,Item,Green));Check(CaptureProtocol.TryRead(Wire(row,2),out capture),"object only CHAT3 rejected");buffer.Observe(capture,true);Check(buffer.Take()==null&&buffer.ReadyCount==1,"pure equipment row entered translation or disappeared");Row queued=buffer.ReadyRows()[0];Check(queued.original==Item&&queued.chinese==Item&&queued.objects==row.objects&&queued.translatedObjects==row.objects&&ChatObjects.CanCompleteLocally(queued,delegate {return false;}),"pure equipment original or metadata changed during direct display");buffer.CompleteReady(1);Check(buffer.Displayed==2&&buffer.ReadyCount==0,"pure equipment direct-display acknowledgement did not follow the immediately displayed pending original");
        Check(!CaptureProtocol.TryRead(Wire(row,3).Replace(row.objects,"1,1,"+Green),out capture),"bad CHAT3 metadata accepted");
        Check(!CaptureProtocol.TryRead(Wire(row,3)+";",out capture)&&!CaptureProtocol.TryRead(null,out capture),"malformed CHAT3 framing accepted");
        Check(CaptureProtocol.TryRead("CBRETURN|CHAT2|legacy-1|1|77||"+Bridge.Hex("hello"),out capture)&&String.IsNullOrEmpty(capture.Row.objects),"CHAT2 compatibility lost");
        foreach(int prefix in new[]{0,1499,1500,1501}) {
            text=new String('a',prefix)+Item+" tail "+new String('b',1501);row=WithObjects(text,Span(text,Item,Green));buffer=new ChatBuffer();buffer.Observe(new CaptureEvent{Channel=row.channel,Row=row},true);var joined=new StringBuilder();int objectCount=0;
            while((queued=buffer.Take())!=null) {Check(queued.original.Length>0&&queued.original.Length<=1500,"ordinary object split exceeded row bound");var spans=ChatObjects.Read(queued.original,queued.objects);objectCount+=spans.Count;foreach(var span in spans)Check(span.Value==Item&&span.Color==Green,"object was cut at 1500 boundary");joined.Append(queued.original);}
            Check(joined.ToString()==text&&objectCount==1,"1500 boundary lost/repeated object or prose");
        }
        text="【物品："+new String('中',1500)+"】";row=WithObjects(text,Span(text,text,Green));buffer=new ChatBuffer();buffer.Observe(new CaptureEvent{Channel=row.channel,Row=row},true);Check(buffer.Take()==null&&buffer.ReadyCount==1,"single oversized object entered translation or was lost");queued=buffer.ReadyRows()[0];Check(queued.original==text&&queued.chinese==text&&queued.objects==row.objects&&queued.translatedObjects==row.objects,"single oversized object or its metadata was cut during direct display");Check(Translate(queued,delegate(string value) {throw new InvalidOperationException("oversized object sent online");})==text,"oversized local object was not preserved");
    }
    static void InteractionProtocol() {
        long maximum=ChatObjects.MaximumSafeInteger;Row row=WithObjects(Item,Interactive(Item,Item,maximum));CaptureEvent capture;
        Check(CaptureProtocol.TryRead(Wire4(row),out capture)&&capture.Id=="fixture-1:1"&&capture.Row.objects==row.objects,"CHAT4 envelope rejected or metadata changed");Identity(ChatObjects.Read(capture.Row.original,capture.Row.objects)[0],maximum,"CHAT4 lost exact interaction values");
        Check(!CaptureProtocol.TryRead(Wire(row),out capture),"CHAT3 accepted six-field metadata");Row legacy=WithObjects(Item,Span(Item,Item,Green));Check(!CaptureProtocol.TryRead(Wire4(legacy),out capture),"CHAT4 accepted legacy three-field metadata");
        var zero=Span(Item,Item,Green);zero.HasInteractionMetadata=true;row=WithObjects(Item,zero);Check(CaptureProtocol.TryRead(Wire4(row),out capture),"CHAT4 zero interaction rejected");var buffer=new ChatBuffer();buffer.Observe(capture,true);Check(buffer.Take()==null&&buffer.ReadyCount==1,"zero-stamp item entered translation or disappeared");Row queued=buffer.ReadyRows()[0];Check(queued.original==Item&&queued.chinese==Item,"zero-stamp item original changed during direct display");Translate(queued,delegate {throw new InvalidOperationException("zero-stamp item went online");});
        Check(queued.objects==row.objects&&queued.translatedObjects==row.objects&&ChatObjects.Read(queued.chinese,queued.translatedObjects)[0].ItemId==0,"display-only CHAT4 changed during queue/translation");
        var text=new StringBuilder();var objects=new List<ChatObjectSpan>();for(int i=0;i<32;i++) {objects.Add(Interactive(Item,Item,maximum-i));objects[i].Start=text.Length;text.Append(Item);}
        text.Append('a',8000-Bridge.GameDraftEncoding.GetByteCount(text.ToString()));row=WithObjects(text.ToString(),objects.ToArray());row.who=new String('中',120);string wire=Wire4(row);
        Check(wire.Length>18000&&wire.Length<=22000&&CaptureProtocol.TryRead("Info: "+wire,out capture)&&capture.Row.original==row.original,"largest CHAT4 line did not fit its framing envelope");
        Check(!CaptureProtocol.TryRead(new String(' ',22001-wire.Length)+wire,out capture),"overlong CHAT4 frame accepted");row.original+="a";Check(!CaptureProtocol.TryRead(Wire4(row),out capture),"CHAT4 exceeded 8000-byte body bound");
        row=WithObjects(Item,Interactive(Item,Item,maximum));string oversized=Wire4(row).Substring(0,Wire4(row).LastIndexOf('|')+1)+new String('1',ChatObjects.MaximumMetadataLength+1);Check(!CaptureProtocol.TryRead(oversized,out capture),"CHAT4 exceeded metadata length bound");
    }
    static void InteractionRoundtrip() {
        string root=Path.Combine(Path.GetTempPath(),"lb-object-clicks-"+Guid.NewGuid().ToString("N"));long maximum=ChatObjects.MaximumSafeInteger;
        try {
            Directory.CreateDirectory(Bridge.Addon(root));File.WriteAllText(Path.Combine(Bridge.Addon(root),"cbreturn-owned.txt"),Bridge.Folder+" clickable object fixture");
            string text=new String('a',1499)+Item+" and "+Item+" tail";Row row=WithObjects(text,Interactive(text,Item,maximum),Interactive(text,Item,maximum-1,1500));CaptureEvent capture;
            Check(CaptureProtocol.TryRead(Wire4(row),out capture),"clickable split source rejected");var buffer=new ChatBuffer();buffer.Observe(capture,true);var rows=new List<Row>();Row queued;
            while((queued=buffer.Take())!=null) {Translate(queued,delegate(string value) {Check(!value.Contains("【物品："),"clickable object reached provider");return Task.FromResult("译文");});rows.Add(queued);}
            Check(rows.Count==2&&rows[0].original.Length==1499,"object-safe boundary changed for clickable row");Bridge.Publish(root,rows,true,true);var read=Bridge.ReadRows(root);Check(read.Count==2,"clickable history lost sliced rows");int found=0;
            for(int r=0;r<read.Count;r++) {Check(read[r].original==rows[r].original&&read[r].chinese==rows[r].chinese&&(read[r].objects??"")==(rows[r].objects??"")&&(read[r].translatedObjects??"")==(rows[r].translatedObjects??"")&&read[r].order==rows[r].order,"queue/translation/history changed object or prose data");var original=ChatObjects.Read(read[r].original,read[r].objects);var translated=ChatObjects.Read(read[r].chinese,read[r].translatedObjects);Check(original.Count==translated.Count,"translated instance count changed");for(int i=0;i<original.Count;i++) {Identity(original[i],maximum-found,"source history interaction changed");Identity(translated[i],maximum-found,"translated history interaction changed");Check(original[i].Value==Item&&translated[i].Value==Item&&original[i].Color==Green&&translated[i].Color==Green,"same named/same colored item was replaced");found++;}}
            Check(found==2,"distinct clickable instances merged");string preserved=File.ReadAllText(Path.Combine(Bridge.Addon(root),"Initial.lua"));row=WithObjects(Item,Interactive(Item,Item,maximum));row.objects=row.objects.Replace(maximum.ToString(),"9007199254740992");bool rejected=false;try {Bridge.Publish(root,new[]{row},true,true);}catch(IOException) {rejected=true;}
            Check(rejected&&File.ReadAllText(Path.Combine(Bridge.Addon(root),"Initial.lua"))==preserved,"invalid interaction replaced valid history");
        }finally {if(Directory.Exists(root))Directory.Delete(root,true);}
    }
    static void ReaderMetadataAndMedals() {
        string root=Path.Combine(Path.GetTempPath(),"lb-reader-metadata-"+Guid.NewGuid().ToString("N"));
        try {
            Directory.CreateDirectory(Bridge.Addon(root));File.WriteAllText(Path.Combine(Bridge.Addon(root),"cbreturn-owned.txt"),Bridge.Folder+" reader metadata fixture");
            string medal="【成就：测试成就】",text="hello "+medal;var span=new ChatObjectSpan {Start=6,Length=medal.Length,Color=Green,ItemId=123456,ObjectKind=2,CapturedWorldMs=5000,CapturedPlayMs=1000,HasInteractionMetadata=true};Row row=WithObjects(text,span);row.id="metadata-fixture";row.sourceId="session:5";row.session="session";row.direction="out";row.recipient="对方角色";row.shard="Server";row.senderUnique="sender-uid";row.recipientUnique="recipient-uid";row.kind="whisper";row.translationState="pending";row.chinese=row.original;row.translatedObjects=row.objects;
            var parsed=ChatObjects.Read(text,row.objects);Check(parsed.Count==1&&parsed[0].ObjectKind==2&&parsed[0].ItemId==123456&&row.objects.EndsWith(",2",StringComparison.Ordinal),"medal identity/kind missing");
            List<ChatObjectSpan> invalidMedal;string sixField=row.objects.Substring(0,row.objects.LastIndexOf(','));Check(!ChatObjects.TryRead(text,sixField,out invalidMedal)&&!ChatObjects.TryRead(text,sixField+",3",out invalidMedal),"live medal accepted as item or unsupported object kind");
            var wrongKind=new ChatObjectSpan {Start=0,Length=Item.Length,Color=Green,ObjectKind=2,HasInteractionMetadata=true};Check(!ChatObjects.TryRead(Item,ChatObjects.Encode(Item,new[]{wrongKind}),out invalidMedal),"typed medal accepted an item label");
            Check(ChatObjects.Read(text.Substring(6),ChatObjects.Slice(text,parsed,6,medal.Length))[0].ObjectKind==2,"slicing lost medal kind");
            row.nativeStyle="system_quests";
            Translate(row,delegate {return Task.FromResult("你好");});row.translationState="ready";Check(ChatObjects.Read(row.chinese,row.translatedObjects)[0].ObjectKind==2&&ChatObjects.Read(row.chinese,row.translatedObjects)[0].ItemId==123456&&row.nativeStyle=="system_quests","translation lost medal identity or native style");
            Bridge.Publish(root,new[]{row},true,true,historyLimit:160,notifications:new ReaderOptions {social=true,progress=true,partyLoot=true});var read=Bridge.ReadRows(root);Check(read.Count==1&&read[0].id==row.id&&read[0].recipient==row.recipient&&read[0].shard==row.shard&&read[0].senderUnique==row.senderUnique&&read[0].recipientUnique==row.recipientUnique&&read[0].sourceId==row.sourceId&&read[0].session==row.session&&read[0].direction=="out"&&read[0].kind=="whisper"&&read[0].translationState=="ready"&&ChatObjects.Read(read[0].chinese,read[0].translatedObjects)[0].ObjectKind==2,"reader metadata/medal publication roundtrip failed");
            Check(read[0].nativeStyle==row.nativeStyle&&ChatObjects.Read(read[0].chinese,read[0].translatedObjects)[0].Color==Green,"native color metadata changed medal quality or was lost in publication");
            string lua=File.ReadAllText(Path.Combine(Bridge.Addon(root),"Initial.lua"));Check(lua.Contains("historyLimit=160,notifications={social=true,progress=true,partyLoot=true}"),"reader options not published");
            var history=new List<Row>();for(int i=0;i<350;i++)history.Add(new Row {id="row-"+i,order=i+1,channel=77,original="hi",chinese="你好"});Check(Bridge.RetainHistory(history,160).Count==160&&Bridge.RetainHistory(history,320).Count==320&&Bridge.RetainHistory(history,99999).Count==80,"history choices unbounded or ignored");Bridge.Publish(root,history,true,true,historyLimit:160);Check(Bridge.ReadRows(root).Count==160,"configured history limit lost on reload");
            row.recipient="bad\nrecipient";bool rejected=false;try {Bridge.Publish(root,new[]{row},true,true);}catch(IOException) {rejected=true;}Check(rejected&&Bridge.ReadRows(root).Count==160,"invalid metadata replaced valid history");
        } finally {if(Directory.Exists(root))Directory.Delete(root,true);}
        Console.WriteLine("PASS: recipient/shard/source/translation metadata and medal IDs through translation/slicing/history, bounded history choices and invalid identity atomic rejection");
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
    public static void Run() {Parsing();InteractionParsing();Translation();ProtocolAndSlices();InteractionProtocol();Persistence();InteractionRoundtrip();ReaderMetadataAndMedals();Console.WriteLine("PASS: CHAT2/CHAT3 compatibility, CHAT4 exact item/clock identities through capture, queue, slicing, prose-only translation and history; canonical safe integers, display-only fallback, achievements, same-name/color instances, 32-object/4096-metadata/8000-byte framing bounds and safe invalid-publication rejection");}
}
}
