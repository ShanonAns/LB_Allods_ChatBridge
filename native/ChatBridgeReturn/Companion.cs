using System;
using System.Collections.Generic;
using System.Drawing;
using System.Diagnostics;
using System.IO;
using System.Text.RegularExpressions;
using System.Threading.Tasks;
using System.Web.Script.Serialization;
using System.Windows.Forms;

namespace ChatBridgeReturn {
public sealed class UiPreferences {public float FontSize=12;public int ReadingFontSize=22,RefreshSeconds=3;public long SettingsRevision;public string Provider=TranslationServices.DefaultProvider,GameLanguage="ru";public int QueueLimit=200;public int[] HiddenChannels=new int[0];public string GameRoot;}
public sealed class App : Form {
    readonly TextBox key=new TextBox(),status=new TextBox(),draftInput=new TextBox(),draftPreview=new TextBox();
    readonly ComboBox providerChoice=new ComboBox(),draftLanguage=new ComboBox();readonly Label providerHint=new Label(),privacyNotice=new Label();readonly TableLayoutPanel keyArea=new TableLayoutPanel();
    readonly SoftButton choose=new SoftButton(),start=new SoftButton {Primary=true},scan=new SoftButton(),uninstall=new SoftButton(),serviceTest=new SoftButton(),draftTranslate=new SoftButton {Primary=true},draftCancel=new SoftButton();
    readonly CheckBox rememberKey=new CheckBox();
    readonly SoftButton draftOnly=new SoftButton(),draftCopy=new SoftButton(),draftFill=new SoftButton();
    readonly CheckBox capture=new CheckBox(),auto=new CheckBox();
    readonly NumericUpDown fontSize=new NumericUpDown(),refreshSeconds=new NumericUpDown();
    readonly ContentTabs tabs=new ContentTabs();readonly ComboBox candidates=new ComboBox();
    readonly NavigationButton[] navigation=new NavigationButton[4];readonly SoftButton background=new SoftButton();
    AppLifetime lifetime;TableLayoutPanel homeSplit;Control homeLeft,homeRight;bool homeStacked;
    readonly Label homeState=new Label(),homeDetail=new Label(),finderHint=new Label(),keyState=new Label(),numbers=new Label(),legacyHint=new Label(),draftState=new Label();readonly LinkLabel deepSeekLink=new LinkLabel();
    readonly SoftButton[] fonts=new SoftButton[3];
    readonly ReadingPreview preview=new ReadingPreview();readonly Icon appIcon=Branding.CreateIcon();
    readonly List<Row> rows=new List<Row>();readonly HashSet<string> activeRevisions=new HashSet<string>();readonly Queue<string> revisionOrder=new Queue<string>();
    readonly ChatBuffer buffer=new ChatBuffer();readonly LogTail tail=new LogTail();readonly Timer timer=new Timer();
    readonly string preferencesFile,credentialsFile;readonly bool fixtureMode;
    System.Threading.CancellationTokenSource activeRequest;
    GameDraft pendingDraft;string pendingDraftRoot,draftCleanupRoot,draftCleanupMessage;DateTime pendingDraftExpiresUtc;bool drafting;
    ComposeRequest queuedCompose,activeCompose;ComposeStatus composeStatus;string composeStatusRoot,pendingDraftComposeId,previewLanguage="ru";bool composePublishPending;
    readonly HashSet<string> composeSeen=new HashSet<string>();readonly Queue<string> composeSeenOrder=new Queue<string>();
    bool busy,reading,initializing=true,closing,reflowing,discovering,gameReady,migratedLegacy;
    int captureEpoch;long settingsRevision;DateTime next=DateTime.MinValue,lastWarning=DateTime.MinValue,lastGameSeenUtc=DateTime.MinValue;
    string currentRoot,rememberedRoot,publishedRevision,confirmedRevision,lastFailure;
    public App(string initialRoot=null,bool startCapture=false,bool fixture=false) {
        fixtureMode=fixture;
        string local=Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),"LB_Allods_ChatBridge");
        preferencesFile=fixture?null:Path.Combine(local,"preferences.json");credentialsFile=fixture?null:Path.Combine(local,"deepseek.key");
        UiPreferences preferences=ReadPreferences();rememberedRoot=preferences.GameRoot;buffer.Capacity=200;settingsRevision=Math.Max(0,preferences.SettingsRevision);
        Text="LB_Allods_ChatBridge · 巫师之怒聊天翻译 "+Distribution.Version;Icon=appIcon;AutoScaleMode=AutoScaleMode.Dpi;
        float initialFont=12;
        Font=new Font("Microsoft YaHei UI",initialFont);BackColor=Theme.Canvas;ForeColor=Theme.Ink;
        Rectangle work=Screen.PrimaryScreen.WorkingArea;ClientSize=new Size(Math.Min(1180,Math.Max(320,work.Width-40)),Math.Min(800,Math.Max(280,work.Height-64)));
        MinimumSize=new Size(Math.Min(900,work.Width),Math.Min(640,work.Height));StartPosition=FormStartPosition.CenterScreen;
        BuildShell();
        key.UseSystemPasswordChar=true;key.AccessibleName="DeepSeek 密钥";key.Text=DeepSeekSettings.ReadKey(credentialsFile);rememberKey.Text="在这台电脑加密记住";rememberKey.Checked=true;rememberKey.AutoSize=true;
        auto.Checked=true;fontSize.Minimum=22;fontSize.Maximum=30;fontSize.Value=preferences.ReadingFontSize>=28?30:preferences.ReadingFontSize>=24?26:22;
        refreshSeconds.Minimum=2;refreshSeconds.Maximum=60;refreshSeconds.Value=Math.Max(2,Math.Min(60,preferences.RefreshSeconds));
        providerChoice.DropDownStyle=ComboBoxStyle.DropDownList;providerChoice.AccessibleName="翻译服务";foreach(string provider in TranslationServices.ProviderIds)providerChoice.Items.Add(TranslationServices.ChoiceLabel(provider));SelectProvider(preferences.Provider);
        draftLanguage.DropDownStyle=ComboBoxStyle.DropDownList;draftLanguage.Items.AddRange(new object[]{"俄语 · Русский","英语 · English"});draftLanguage.SelectedIndex=preferences.GameLanguage=="en"?1:0;draftLanguage.AccessibleName="发言目标语言";
        BuildHome(tabs.TabPages[0]);BuildDraft(tabs.TabPages[1]);BuildReading(tabs.TabPages[2]);BuildHelp(tabs.TabPages[3]);
        choose.Click+=delegate {SelectRoot();};scan.Click+=async delegate {await Discover();};
        start.Click+=delegate {if(capture.Checked)capture.Checked=false;else {if(SelectedRoot==null)SelectRoot();if(SelectedRoot!=null)StartSelected();}};
        candidates.SelectedIndexChanged+=delegate {SetBusy(busy);};
        capture.CheckedChanged+=delegate {captureEpoch++;if(!capture.Checked) {CancelRequest();CancelCompose("已暂停中文发言，请重新点击翻译。");DiscardDraft("已暂停，取消等待填入；游戏内已有内容请自行检查。",false);}OptionsChanged();};
        fontSize.ValueChanged+=delegate {ApplyReadingChoice();};
        refreshSeconds.ValueChanged+=delegate {SavePreferences();PublishReading();};
        providerChoice.SelectedIndexChanged+=delegate {lastFailure=null;next=TranslationServices.NextAvailableAt(Provider);UpdateProvider();SavePreferences();};
        key.TextChanged+=delegate {lastFailure=null;UpdateKeyState();};rememberKey.CheckedChanged+=delegate {if(!initializing&&!rememberKey.Checked)try {DeepSeekSettings.StoreKey(credentialsFile,"",false);}catch(Exception ex) {Say(ex.Message);}};
        serviceTest.Click+=async delegate {await TestService();};uninstall.Click+=delegate {Remove();};draftTranslate.Click+=async delegate {await DraftToGame();};draftOnly.Click+=async delegate {await DraftToGame(false);};draftLanguage.SelectedIndexChanged+=delegate {SavePreferences();};
        draftCancel.Click+=delegate {if(drafting)CancelRequest();CancelCompose("已取消中文发言；游戏内已有内容请自行检查。");DiscardDraft("已取消等待；游戏内已有内容请自行检查。",true);PublishCompose();};
        draftCopy.Click+=delegate {try {Clipboard.SetText(CopyableDraft());draftState.Text="已复制译文，可以粘贴到游戏聊天栏。";}catch(Exception ex) {draftState.Text="复制失败，请选中译文后按 Ctrl+C。";Say(ex.Message);}};
        draftFill.Click+=delegate {try {if(!gameReady)throw new IOException("请等待游戏连接后再填入，或先复制译文。");QueueDraft(CopyableDraft(),previewLanguage);}catch(Exception ex) {draftState.Text=ex.Message;}};
        timer.Interval=1000;timer.Tick+=async delegate {await Tick();};
        lifetime=new AppLifetime(this,appIcon,delegate {return capture.Checked;},Shutdown,fixture);
        background.Click+=delegate {lifetime.MinimizeToTray();};
        SizeChanged+=delegate {ReflowReading();};tabs.SizeChanged+=delegate {ReflowReading();};
        initializing=false;UpdateFontChoices();UpdateProvider();UpdateKeyState();SetBusy(false);UpdateDiagnostics();
        Say("三种免费翻译可选，无需密钥；也可选择 DeepSeek。只有点击开始才处理新聊天，中文自动跳过。");
        Shown+=async delegate {Rectangle available=Screen.FromControl(this).WorkingArea;Size=new Size(Math.Min(Width,available.Width),Math.Min(Height,available.Height));ReflowReading();tabs.TabPages[0].AutoScrollPosition=Point.Empty;if(fixture)return;if(initialRoot!=null) {string root=GameDiscovery.NormalizeCandidate(initialRoot);if(root!=null) {SetCandidates(new[]{root});if(startCapture)StartSelected();}}else await Discover();};
        if(!fixture)timer.Start();
    }
    protected override void Dispose(bool disposing) {if(disposing) {if(lifetime!=null)lifetime.Dispose();timer.Dispose();}base.Dispose(disposing);if(disposing)appIcon.Dispose();}
    void Shutdown() {if(closing)return;CancelCompose("助手已退出，请重新打开并开始翻译。");closing=true;timer.Stop();CancelRequest();pendingDraft=null;pendingDraftRoot=null;pendingDraftComposeId=null;if(currentRoot!=null)try {PublishRows(currentRoot,rows,false);}catch {}key.Clear();}
    void BuildShell() {
        var outer=new TableLayoutPanel {Dock=DockStyle.Fill,ColumnCount=1,RowCount=3,Margin=Padding.Empty,Padding=Padding.Empty};
        outer.ColumnStyles.Add(new ColumnStyle(SizeType.Percent,100));outer.RowStyles.Add(new RowStyle(SizeType.Absolute,94));outer.RowStyles.Add(new RowStyle(SizeType.Percent,100));outer.RowStyles.Add(new RowStyle(SizeType.Absolute,32));Controls.Add(outer);
        outer.Controls.Add(new BrandBanner {Dock=DockStyle.Fill},0,0);
        var workspace=new TableLayoutPanel {Dock=DockStyle.Fill,ColumnCount=2,RowCount=1,Margin=Padding.Empty,Padding=Padding.Empty};workspace.ColumnStyles.Add(new ColumnStyle(SizeType.Absolute,184));workspace.ColumnStyles.Add(new ColumnStyle(SizeType.Percent,100));workspace.RowStyles.Add(new RowStyle(SizeType.Percent,100));outer.Controls.Add(workspace,0,1);
        var rail=new TableLayoutPanel {Dock=DockStyle.Fill,ColumnCount=1,RowCount=7,BackColor=Theme.Navy,Padding=new Padding(14,20,14,12),Margin=Padding.Empty};rail.ColumnStyles.Add(new ColumnStyle(SizeType.Percent,100));rail.RowStyles.Add(new RowStyle(SizeType.Absolute,32));for(int i=0;i<4;i++)rail.RowStyles.Add(new RowStyle(SizeType.Absolute,70));rail.RowStyles.Add(new RowStyle(SizeType.Percent,100));rail.RowStyles.Add(new RowStyle(SizeType.Absolute,92));workspace.Controls.Add(rail,0,0);
        var railTitle=Label("冒险者的聊天助手");railTitle.Font=new Font(Font.FontFamily,9);railTitle.ForeColor=Color.FromArgb(158,178,210);rail.Controls.Add(railTitle,0,0);
        string[] titles={"开始翻译","交流状态","阅读设置","使用帮助"},descriptions={"连接与服务","游戏发言进度","字号与刷新","图解与常见问题"};
        for(int i=0;i<4;i++) {int index=i;var nav=new NavigationButton {Text=titles[i],Detail=descriptions[i],Dock=DockStyle.Fill,Selected=i==0};navigation[i]=nav;nav.Click+=delegate {tabs.SelectedIndex=index;};rail.Controls.Add(nav,0,i+1);tabs.TabPages.Add(new TabPage(titles[i]) {AutoScroll=true,BackColor=Theme.Canvas,Padding=Padding.Empty});}
        var railNote=Muted("游戏内输入与阅读\n助手在后台完成翻译\n\nLB · 1.0 正式版");railNote.Font=new Font(Font.FontFamily,9);railNote.ForeColor=Color.FromArgb(158,178,210);railNote.Margin=new Padding(8,0,0,0);rail.Controls.Add(railNote,0,6);
        tabs.Dock=DockStyle.Fill;tabs.Margin=new Padding(22,14,22,0);workspace.Controls.Add(tabs,1,0);tabs.SelectedIndexChanged+=delegate {for(int i=0;i<navigation.Length;i++) {navigation[i].Selected=tabs.SelectedIndex==i;navigation[i].Invalidate();}ReflowReading();};
        var footer=Muted("保持助手运行，才能持续翻译和中文交流  ·  最小化到托盘可继续运行  ·  退出会停止服务");footer.Font=new Font(Font.FontFamily,9);footer.Margin=new Padding(204,7,12,0);outer.Controls.Add(footer,0,2);
    }
    static TableLayoutPanel Table(int columns=1) {var table=new TableLayoutPanel {ColumnCount=columns,AutoSize=true,AutoSizeMode=AutoSizeMode.GrowAndShrink,Dock=DockStyle.Top,GrowStyle=TableLayoutPanelGrowStyle.AddRows,Margin=Padding.Empty,Padding=Padding.Empty};if(columns==1)table.ColumnStyles.Add(new ColumnStyle(SizeType.Percent,100));return table;}
    static Label Label(string text) {return new Label {Text=text,AutoSize=true,Margin=new Padding(0,4,0,8),ForeColor=Theme.Ink};}
    static Label Muted(string text) {var label=Label(text);label.ForeColor=Theme.Muted;return label;}
    Label Heading(string text) {var label=Label(text);label.Font=new Font(Font.FontFamily,16,FontStyle.Bold);label.Margin=new Padding(0,0,0,12);return label;}
    TableLayoutPanel Card(Control parent,string heading) {var card=new SoftCard();var table=Table();card.Controls.Add(table);parent.Controls.Add(card);if(heading!=null)table.Controls.Add(Heading(heading));return table;}
    TableLayoutPanel Page(TabPage page) {var body=Table();body.Padding=new Padding(2,18,2,0);page.Controls.Add(body);return body;}
    void BuildHome(TabPage page) {
        var body=Page(page);
        var run=Card(body,"保持连接，让聊天自然发生");run.Controls.Add(Muted("在游戏里看译文、输入中文。请保持此助手运行，最小化到后台也能继续翻译和交流。"));
        var runActions=new FlowLayoutPanel {AutoSize=true,Dock=DockStyle.Top,WrapContents=true,Margin=new Padding(0,4,0,0)};
        start.Text="安装并开始翻译";start.AutoSize=false;start.Size=new Size(234,52);start.Font=new Font(Font.FontFamily,13,FontStyle.Bold);start.Margin=new Padding(0,0,12,4);runActions.Controls.Add(start);
        background.Text="最小化到后台";background.MinimumSize=new Size(174,52);background.AccessibleName="最小化到托盘并保持运行";runActions.Controls.Add(background);run.Controls.Add(runActions);
        homeSplit=Table(2);homeSplit.ColumnStyles.Add(new ColumnStyle(SizeType.Percent,62));homeSplit.ColumnStyles.Add(new ColumnStyle(SizeType.Percent,38));body.Controls.Add(homeSplit);
        var left=Table();homeLeft=left;left.Margin=new Padding(0,0,16,0);homeSplit.Controls.Add(left,0,0);var right=Table();homeRight=right;homeSplit.Controls.Add(right,1,0);
        var setup=Card(left,"游戏与翻译服务");setup.Controls.Add(Muted("游戏位置 · 自动查找并记住"));
        candidates.DropDownStyle=ComboBoxStyle.DropDownList;candidates.Dock=DockStyle.Top;candidates.AccessibleName="游戏安装位置";candidates.Margin=new Padding(0,0,0,8);setup.Controls.Add(candidates);
        var finder=new FlowLayoutPanel {AutoSize=true,Dock=DockStyle.Top,WrapContents=true,Margin=new Padding(0,0,0,4)};
        choose.Text="选择游戏";scan.Text="重新查找";finder.Controls.Add(choose);finder.Controls.Add(scan);setup.Controls.Add(finder);
        finderHint.AutoSize=true;finderHint.ForeColor=Theme.Muted;finderHint.Font=new Font(Font.FontFamily,10);finderHint.Margin=new Padding(0,0,0,14);setup.Controls.Add(finderHint);
        setup.Controls.Add(Muted("翻译服务 · 暂停后可切换"));providerChoice.Dock=DockStyle.Top;providerChoice.Margin=new Padding(0,0,0,8);setup.Controls.Add(providerChoice);
        providerHint.AutoSize=true;providerHint.ForeColor=Theme.Muted;providerHint.Font=new Font(Font.FontFamily,10);providerHint.Margin=new Padding(0,0,0,12);setup.Controls.Add(providerHint);
        keyArea.AutoSize=true;keyArea.AutoSizeMode=AutoSizeMode.GrowAndShrink;keyArea.Dock=DockStyle.Top;keyArea.ColumnCount=1;keyArea.ColumnStyles.Add(new ColumnStyle(SizeType.Percent,100));keyArea.GrowStyle=TableLayoutPanelGrowStyle.AddRows;keyArea.Margin=Padding.Empty;
        keyArea.Controls.Add(Muted("DeepSeek 密钥 · 只需填写一次"));key.Dock=DockStyle.Top;key.Margin=new Padding(0,0,0,8);keyArea.Controls.Add(key);
        keyArea.Controls.Add(rememberKey);keyState.AutoSize=true;keyState.Font=new Font(Font.FontFamily,10);keyState.Margin=new Padding(0,4,0,4);keyArea.Controls.Add(keyState);
        deepSeekLink.Text="打开 DeepSeek 平台 · 创建或查看 API Key  ↗";deepSeekLink.AutoSize=true;deepSeekLink.LinkColor=Theme.Accent;deepSeekLink.ActiveLinkColor=Color.FromArgb(42,64,170);deepSeekLink.Margin=new Padding(0,2,0,10);deepSeekLink.AccessibleName="打开 DeepSeek API Key 管理页面";deepSeekLink.Links.Add(0,deepSeekLink.Text.Length);deepSeekLink.LinkClicked+=delegate {OpenDeepSeekApi();};keyArea.Controls.Add(deepSeekLink);setup.Controls.Add(keyArea);
        privacyNotice.AutoSize=true;privacyNotice.ForeColor=Theme.Muted;privacyNotice.Font=new Font(Font.FontFamily,10);privacyNotice.Margin=new Padding(0,4,0,8);setup.Controls.Add(privacyNotice);
        var state=Card(right,"连接状态");homeState.AutoSize=true;homeState.Font=new Font(Font.FontFamily,15,FontStyle.Bold);homeState.ForeColor=Theme.Accent;homeState.Margin=new Padding(0,0,0,12);state.Controls.Add(homeState);
        homeDetail.AutoSize=true;homeDetail.ForeColor=Theme.Muted;homeDetail.Margin=new Padding(0,0,0,15);state.Controls.Add(homeDetail);legacyHint.AutoSize=true;legacyHint.ForeColor=Color.FromArgb(160,105,31);legacyHint.Margin=new Padding(0,0,0,12);state.Controls.Add(legacyHint);
        numbers.AutoSize=true;numbers.ForeColor=Theme.Ink;numbers.Font=new Font(Font.FontFamily,10);state.Controls.Add(numbers);
        var quick=Card(right,"开始之后");quick.Controls.Add(Label("01  游戏内启用同名插件"));quick.Controls.Add(Label("02  在游戏里阅读和发言"));quick.Controls.Add(Label("03  将助手最小化到后台"));quick.Controls.Add(Muted("初次安装请同时开启用户插件日志。默认每 3 秒检查已有译文，在线翻译耗时另计。"));
    }
    void BuildReading(TabPage page) {
        var body=Page(page);var text=Card(body,"游戏译文，看得舒服就好");text.Controls.Add(Muted("只调整游戏里的译文字号；EXE 的文字和布局保持原样。下方为示意预览。"));
        var sizes=new FlowLayoutPanel {AutoSize=true,Dock=DockStyle.Top,WrapContents=true};string[] names={"标准","大字","特大"};int[] values={22,26,30};
        for(int i=0;i<3;i++) {int value=values[i];fonts[i]=new SoftButton {Text=names[i],MinimumSize=new Size(100,44)};fonts[i].Click+=delegate {if(fontSize.Value==value)ApplyReadingChoice();else fontSize.Value=value;};sizes.Controls.Add(fonts[i]);}text.Controls.Add(sizes);text.Controls.Add(preview);
        text.Controls.Add(Muted("游戏内：旧消息在上，新消息在下。译文后接括号内原文；顶栏可清屏。Alt ＋ 鼠标左键拖动标题移动；直接拖右下角调整大小，字体和按钮同步缩放。"));
        text.Controls.Add(Muted("队伍、团队、地图等沿用游戏原生频道色，原文保持灰色；客户端允许读取时跟随自定义配色。"));
        var refreshCard=Card(body,"多久检查已有译文？");var intervalRow=new FlowLayoutPanel {AutoSize=true,Dock=DockStyle.Top,WrapContents=true};
        intervalRow.Controls.Add(Label("每隔"));refreshSeconds.Width=72;refreshSeconds.Margin=new Padding(6,2,8,0);refreshSeconds.AccessibleName="游戏刷新间隔秒数";intervalRow.Controls.Add(refreshSeconds);intervalRow.Controls.Add(Label("秒检查并更新"));
        foreach(int interval in new[]{3,5,10}) {int seconds=interval;var preset=new SoftButton {Text=seconds+" 秒",MinimumSize=new Size(72,36)};preset.Click+=delegate {refreshSeconds.Value=seconds;};intervalRow.Controls.Add(preset);}refreshCard.Controls.Add(intervalRow);
        refreshCard.Controls.Add(Muted("默认 3 秒，可选 2–60 秒。这是游戏检查已有译文的间隔，并非翻译完成时间；排队和在线服务耗时另计。翻页阅读、拖动和设置时暂缓刷新。"));
        var content=Card(body,"翻译内容 · 玩家聊天");
        content.Controls.Add(Label("自动翻译玩家发来的外文聊天，中文消息自动跳过。"));
        content.Controls.Add(Muted("世界、队伍、公会、私聊等频道自动接入，无需选择编号。NPC 对话与剧情已有汉化，不采集、不送去在线翻译。"));
    }
    void BuildDraft(TabPage page) {
        var body=Page(page);var draft=Card(body,"交流状态 · 游戏内输入，助手在后台翻译");
        draft.Controls.Add(Muted("在游戏插件中展开“中文发言”，选择俄语或英语并提交。这里查看进度和译文，需要时可备用复制。"));
        draftState.AutoSize=true;draftState.ForeColor=Theme.Accent;draftState.Text="等待游戏内的发言请求。请先在首页开始翻译，并保持助手运行。";draftState.Margin=new Padding(0,8,0,14);draft.Controls.Add(draftState);
        draft.Controls.Add(Label("游戏内提交的中文"));
        draftInput.Multiline=true;draftInput.ReadOnly=true;draftInput.ScrollBars=ScrollBars.Vertical;draftInput.WordWrap=true;draftInput.MaxLength=1500;draftInput.Height=74;draftInput.Dock=DockStyle.Top;draftInput.BackColor=Theme.Canvas;draftInput.Margin=new Padding(0,2,0,14);draftInput.AccessibleName="游戏内提交的中文，只读";draft.Controls.Add(draftInput);
        draft.Controls.Add(Label("最近一条译文"));draftPreview.Multiline=true;draftPreview.ReadOnly=true;draftPreview.ScrollBars=ScrollBars.Vertical;draftPreview.WordWrap=true;draftPreview.Height=108;draftPreview.Dock=DockStyle.Top;draftPreview.BackColor=Theme.Canvas;draftPreview.AccessibleName="聊天译文预览";draft.Controls.Add(draftPreview);
        var actions=new FlowLayoutPanel {AutoSize=true,Dock=DockStyle.Top,WrapContents=true,Margin=new Padding(0,14,0,0)};draftCopy.Text="复制译文";draftFill.Text="再次填入游戏";draftCancel.Text="取消等待";actions.Controls.Add(draftCopy);actions.Controls.Add(draftFill);actions.Controls.Add(draftCancel);draft.Controls.Add(actions);
        var tips=Card(body,"译文就绪后，回到游戏完成发送");tips.Controls.Add(Label("打开原生聊天栏 → 等待自动填入 → 检查后手动发送"));
        tips.Controls.Add(Muted("使用自己设置的游戏聊天快捷键（通常 Enter）。填入会替换输入框当时的草稿；助手不会自动按键或发送。等待最多 90 秒，取消后请检查游戏输入框。"));
        tips.Controls.Add(Muted("保持 EXE 运行是游戏翻译和中文交流的前提。最小化到后台会继续工作；真正退出后，这两项服务都会停止。"));
    }
    void BuildHelp(TabPage page) {
        var body=Page(page);var stay=Card(body,"使用期间，请保持助手运行");stay.Controls.Add(Muted("游戏内翻译和中文交流都由 EXE 提供。点首页“最小化到后台”或窗口最小化按钮可继续运行；在托盘双击图标恢复。关闭窗口时，可选择后台运行、退出或取消。退出会停止新的翻译和发言处理。"));
        var quick=Card(body,"三步开始 · 第一次使用");quick.Controls.Add(new QuickStartIllustration());
        quick.Controls.Add(Muted("需要发言时，在游戏插件内展开“中文发言”，输入中文并选择俄语／英语，再点翻译。译文就绪后，按游戏聊天快捷键（通常 Enter）打开原生聊天栏，随后自动填入；检查频道和内容后手动发送。可在助手的“交流状态”页查看进度、预览和复制译文。"));
        var help=Card(body,"使用时的几个小提示");
        help.Controls.Add(Label("游戏里没有面板，或出现两个设置窗？"));help.Controls.Add(Muted("重启游戏，启用 LB_Allods_ChatBridge 和用户插件日志。若仍看到“聊天采集设置”，停用旧 ChatBridge，只保留新版。"));
        help.Controls.Add(Label("想调整位置、大小或字号？"));help.Controls.Add(Muted("按住 Alt ＋ 鼠标左键拖动标题移动；直接按住右下角拖动可拉宽、缩窄或调整高度，字体和按钮随宽度缩放，内容重新分页。松手保存尺寸；点“设置”可选字号，“标准宽度／加宽模式”或“恢复默认”可取消自定义尺寸。顶栏“清屏”隐藏当前内容，新消息继续显示。"));
        help.Controls.Add(Label("一直没有译文？"));help.Controls.Add(Muted("免费服务可能限流或暂时无法连接；DeepSeek 模式请检查密钥与余额。仅处理开始后的新消息，中文会跳过。"));
        help.Controls.Add(Label("游戏缩写和黑话还在吗？"));help.Controls.Add(Muted("已恢复内置 "+GameGlossary.EntryCount+" 条词句。完整匹配在本机直接翻译，其他句子仅在 AI 模式提供术语提示；不会替换人名中的片段。"));
        var apiGuide=Card(body,"DeepSeek API Key · 3 步设置");
        apiGuide.Controls.Add(new QuickStartIllustration(true));
        apiGuide.Controls.Add(Label("01  打开官方 API 平台并登录账号"));
        apiGuide.Controls.Add(Label("02  在 API Keys 页面创建密钥，并立即复制保存"));
        apiGuide.Controls.Add(Label("03  返回“开始翻译”，选择 DeepSeek 后粘贴密钥"));
        apiGuide.Controls.Add(Muted("API 使用按 DeepSeek 账号用量计费；密钥请勿分享。助手可选择仅本机加密记住。"));
        var apiPortal=new LinkLabel {Text="前往 DeepSeek API Keys ↗",AutoSize=true,LinkColor=Theme.Accent,ActiveLinkColor=Color.FromArgb(42,64,170),Margin=new Padding(0,6,0,4),AccessibleName="打开 DeepSeek API Keys"};apiPortal.Links.Add(0,apiPortal.Text.Length);apiPortal.LinkClicked+=delegate {OpenDeepSeekApi();};apiGuide.Controls.Add(apiPortal);
        var services=Card(body,"免费翻译怎么选？");services.Controls.Add(Muted("三种免费服务均无需密钥。没有任何一项能保证 3 秒出译文；服务失败后，可暂停并切换，不会自动转为付费。"));foreach(string provider in TranslationServices.ProviderIds) {services.Controls.Add(Label(TranslationServices.ChoiceLabel(provider)));services.Controls.Add(Muted(TranslationServices.Description(provider)));}var actions=new FlowLayoutPanel {AutoSize=true,Dock=DockStyle.Top,WrapContents=true};serviceTest.Text="试译一句示例";uninstall.Text="卸载插件";actions.Controls.Add(serviceTest);actions.Controls.Add(uninstall);help.Controls.Add(actions);
        help.Controls.Add(Muted("示例测试只发送一句预设英文到所选服务；DeepSeek 按账户用量计费。卸载会保留可恢复副本。"));
        var toggle=new SoftButton {Text="展开运行详情",MinimumSize=new Size(180,42)};body.Controls.Add(toggle);
        var details=new SoftCard {Visible=false};var detailsBody=Table();details.Controls.Add(detailsBody);body.Controls.Add(details);
        detailsBody.Controls.Add(Muted("这些信息仅用于排查；不会显示聊天正文或密钥。"));status.Multiline=true;status.ReadOnly=true;status.ScrollBars=ScrollBars.Vertical;status.Dock=DockStyle.Top;status.Height=190;status.BackColor=Color.White;status.Font=new Font(Font.FontFamily,10);detailsBody.Controls.Add(status);
        toggle.Click+=delegate {details.Visible=!details.Visible;toggle.Text=details.Visible?"收起运行详情":"展开运行详情";ReflowReading();};
    }
    void OpenDeepSeekApi() {try {System.Diagnostics.Process.Start(new ProcessStartInfo("https://platform.deepseek.com/api_keys") {UseShellExecute=true});}catch(Exception ex) {Say("无法自动打开浏览器，请手动访问 https://platform.deepseek.com/api_keys。"+ex.Message);}}
    void ApplyReadingChoice() {settingsRevision=Math.Max(settingsRevision+1,(long)(DateTime.UtcNow-new DateTime(1970,1,1)).TotalMilliseconds);UpdateFontChoices();ReflowReading();SavePreferences();PublishReading();}
    void UpdateFontChoices() {int selected=fontSize.Value>=28?2:fontSize.Value>=24?1:0;for(int i=0;i<fonts.Length;i++)if(fonts[i]!=null) {fonts[i].Selected=i==selected;fonts[i].Invalidate();}preview.Font=new Font(Font.FontFamily,(float)fontSize.Value,FontStyle.Regular,GraphicsUnit.Pixel);preview.Height=170;preview.Invalidate();tabs.Invalidate();}

    void UpdateKeyState() {bool valid=DeepSeekSettings.ValidKey(key.Text.Trim());keyState.Text=valid?"密钥已填好 · 开始时自动保存选择":"粘贴 DeepSeek 平台创建的 API 密钥即可";keyState.ForeColor=valid?Color.FromArgb(38,131,103):Theme.Muted;UpdateHome();}
    string Provider {get {return providerChoice.SelectedIndex>=0&&providerChoice.SelectedIndex<TranslationServices.ProviderIds.Length?TranslationServices.ProviderIds[providerChoice.SelectedIndex]:TranslationServices.DefaultProvider;}}
    void SelectProvider(string provider) {providerChoice.SelectedIndex=Array.IndexOf(TranslationServices.ProviderIds,TranslationServices.NormalizeProvider(provider));}
    void UpdateProvider() {bool deep=TranslationServices.RequiresKey(Provider);keyArea.Visible=deep;providerHint.Text=TranslationServices.Description(Provider);privacyNotice.Text="开始后，所选外文发送到 "+TranslationServices.DisplayName(Provider)+(deep?"，按账户用量计费；中文自动跳过。":"；不会自动转付费，中文自动跳过。");UpdateKeyState();ReflowReading();}
    string PublishRows(string root,IList<Row> values,bool enabled) {
        GameDraft draft=enabled&&pendingDraft!=null&&DateTime.UtcNow<pendingDraftExpiresUtc&&String.Equals(root,pendingDraftRoot,StringComparison.OrdinalIgnoreCase)?pendingDraft:null;
        string revision=Bridge.Publish(root,values,enabled,true,(int)refreshSeconds.Value,(int)fontSize.Value,settingsRevision,draft,String.Equals(root,composeStatusRoot,StringComparison.OrdinalIgnoreCase)?composeStatus:null);
        if(draft==null&&String.Equals(root,draftCleanupRoot,StringComparison.OrdinalIgnoreCase)) {draftCleanupRoot=null;draftState.Text=draftCleanupMessage;UpdateDraftControls();}
        return revision;
    }
    void DiscardDraft(string message,bool publish) {
        bool hadDraft=pendingDraft!=null;string root=pendingDraftRoot;
        if(hadDraft&&pendingDraftComposeId!=null&&composeStatus!=null&&composeStatus.Id==pendingDraftComposeId&&(composeStatus.State=="ready"||composeStatus.State=="processing")) {composeStatus.State="cancelled";composeStatus.Message=message;}
        pendingDraft=null;pendingDraftRoot=null;pendingDraftComposeId=null;
        if(hadDraft||drafting)draftState.Text=message;
        if(hadDraft) {draftCleanupRoot=root;draftCleanupMessage=message;}
        if(publish&&hadDraft&&currentRoot!=null)try {RecordRevision(PublishRows(currentRoot,rows,capture.Checked),false);}catch(Exception ex) {draftState.Text="未能清除待填入文件，正在重试；请检查游戏输入框。";Say(ex.Message);}
        if(!closing)UpdateDraftControls();
    }
    void QueueDraft(string text,string language="ru",string composeId=null) {
        if(draftCleanupRoot!=null)throw new IOException("正在清理上次草稿，请稍后重试。");
        var draft=new GameDraft(text,language);draftPreview.Text=draft.Text;previewLanguage=draft.Language;pendingDraft=draft;pendingDraftRoot=currentRoot;pendingDraftComposeId=composeId;pendingDraftExpiresUtc=DateTime.UtcNow.AddSeconds(90);
        if(composeId!=null&&composeStatus!=null&&composeStatus.Id==composeId)composeStatus.DraftRevision=draft.Id;
        try {RecordRevision(PublishRows(currentRoot,rows,capture.Checked),false);}
        catch {pendingDraft=null;pendingDraftRoot=null;pendingDraftComposeId=null;throw;}
        draftPreview.Text=draft.Text;draftState.Text=DraftReadyMessage(draft.Language);Say("译文草稿已排入，请按游戏聊天快捷键（通常 Enter）打开原生聊天栏；自动填入后请检查并手动发送。");UpdateDraftControls();
    }
    void ObserveDraftReceipt(string line) {
        var receipt=Regex.Match(line,@"CBRETURN\|DRAFT_(APPLIED|FAILED|WAITING)\|([a-f0-9]{32})(?:$|\s)");
        if(!receipt.Success||pendingDraft==null||receipt.Groups[2].Value!=pendingDraft.Id||!String.Equals(currentRoot,pendingDraftRoot,StringComparison.OrdinalIgnoreCase))return;
        if(receipt.Groups[1].Value=="WAITING") {draftState.Text=DraftReadyMessage(pendingDraft.Language);UpdateDraftControls();return;}
        bool applied=receipt.Groups[1].Value=="APPLIED";
        string message=applied?"游戏已确认填入"+GameLanguageName(pendingDraft.Language)+"，请检查频道和内容，再手动发送。":"游戏未能填入。可以在助手复制译文，再粘贴到游戏。";
        if(pendingDraftComposeId!=null&&composeStatus!=null&&composeStatus.Id==pendingDraftComposeId) {composeStatus.State=applied?"complete":"failed";composeStatus.Message=message;}
        DiscardDraft(message,true);Say(message);
    }
    void ExpireDraft() {if(pendingDraft!=null&&DateTime.UtcNow>=pendingDraftExpiresUtc) {if(pendingDraftComposeId!=null&&composeStatus!=null&&composeStatus.Id==pendingDraftComposeId) {composeStatus.State="failed";composeStatus.Message="90 秒内未收到游戏确认，请在助手复制译文或重试。";}DiscardDraft("90 秒内未收到游戏确认，已取消等待；请检查游戏输入框后重试。",true);}}
    void RetryDraftCleanup() {
        if(draftCleanupRoot==null)return;string root=draftCleanupRoot;
        try {if(String.Equals(root,currentRoot,StringComparison.OrdinalIgnoreCase))RecordRevision(PublishRows(root,rows,capture.Checked),false);else {Bridge.Publish(root,Bridge.ReadRows(root),false,true,(int)refreshSeconds.Value,(int)fontSize.Value,settingsRevision);draftCleanupRoot=null;}UpdateDraftControls();}
        catch(IOException) {}catch(UnauthorizedAccessException) {}
    }
    static string GameLanguageName(string language) {return language=="en"?"英语":"俄语";}
    static string DraftReadyMessage(string language) {return GameLanguageName(language)+"译文已就绪：请按游戏聊天快捷键（通常 Enter）打开原生聊天栏，随后自动填入；检查频道和内容后手动发送。（最多等待 90 秒）";}
    string SelectedGameLanguage {get {return draftLanguage.SelectedIndex==1?"en":"ru";}}
    string CopyableDraft() {return TranslationServices.ValidateGameDraft(draftPreview.Text,previewLanguage);}
    void PublishCompose() {
        if(currentRoot==null||composeStatus==null||closing)return;
        try {RecordRevision(PublishRows(currentRoot,rows,capture.Checked),false);composePublishPending=false;}
        catch(IOException) {composePublishPending=true;}catch(UnauthorizedAccessException) {composePublishPending=true;}
    }
    void SetComposeState(ComposeRequest request,string state,string message,bool publish=true) {
        composeStatus=new ComposeStatus {Id=request.Id,State=state,Language=request.Language,Message=message,Input=request.Input};composeStatusRoot=request.Root;
        if(publish)PublishCompose();
    }
    void CancelCompose(string message) {
        ComposeRequest request=queuedCompose??activeCompose;queuedCompose=null;
        if(activeCompose!=null)CancelRequest();
        if(request!=null)SetComposeState(request,"cancelled",message,false);
        else if(pendingDraftComposeId!=null&&composeStatus!=null&&composeStatus.Id==pendingDraftComposeId) {composeStatus.State="cancelled";composeStatus.Message=message;}
        if(!closing)UpdateDraftControls();
    }
    void ObserveCompose(string line) {
        var cancel=Regex.Match(line,@"CBRETURN\|COMPOSE_CANCEL\|([a-f0-9]{32})\|([A-Za-z0-9]{1,80})[ \t\r]*$");
        if(cancel.Success) {
            string id=cancel.Groups[1].Value;
            if(capture.Checked&&IsActiveRevision(cancel.Groups[2].Value)&&((queuedCompose!=null&&queuedCompose.Id==id)||(activeCompose!=null&&activeCompose.Id==id)||pendingDraftComposeId==id)) {CancelCompose("已取消中文发言；已填入的内容请自行检查。");DiscardDraft("已取消等待；游戏内已有内容请自行检查。",true);PublishCompose();}return;
        }
        ComposeRequest request;if(!ComposeRequest.TryRead(line,out request)) {
            var envelope=Regex.Match(line,@"CBRETURN\|COMPOSE\|([a-f0-9]{32})\|(ru|en)\|([A-Za-z0-9]{1,80})\|[^\r\n]*$");
            if(envelope.Success&&capture.Checked&&IsActiveRevision(envelope.Groups[3].Value)&&queuedCompose==null&&activeCompose==null&&pendingDraftComposeId==null&&composeSeen.Add(envelope.Groups[1].Value)) {
                composeSeenOrder.Enqueue(envelope.Groups[1].Value);if(composeSeenOrder.Count>512)composeSeen.Remove(composeSeenOrder.Dequeue());
                SetComposeState(new ComposeRequest {Id=envelope.Groups[1].Value,Language=envelope.Groups[2].Value,Root=currentRoot,Input=""},"failed","输入无法按游戏编码读取，请使用单行中文，去掉表情或特殊符号后重试；也可在助手输入。");
            }return;
        }
        if(!composeSeen.Add(request.Id))return;composeSeenOrder.Enqueue(request.Id);if(composeSeenOrder.Count>512)composeSeen.Remove(composeSeenOrder.Dequeue());
        if(!capture.Checked||!IsActiveRevision(request.Revision)||currentRoot==null)return;
        request.Root=currentRoot;request.Epoch=captureEpoch;
        if(queuedCompose!=null||activeCompose!=null||pendingDraftComposeId!=null)return;
        if(drafting)CancelRequest();
        if(pendingDraft!=null)DiscardDraft("旧草稿已取消，新的游戏内发言已排队。",true);
        if(draftCleanupRoot!=null)draftCleanupMessage="旧草稿已取消，新的游戏内发言已排队。";
        gameReady=true;lastGameSeenUtc=DateTime.UtcNow;queuedCompose=request;draftInput.Text=request.Input;draftLanguage.SelectedIndex=request.Language=="en"?1:0;draftPreview.Clear();
        draftState.Text=draftCleanupRoot!=null?"游戏内中文发言已排队，正在清理旧草稿…":drafting?"游戏内中文发言已排队，正在取消上次翻译…":"游戏内中文发言已排队，等待翻译服务…";SetComposeState(request,"queued",draftState.Text);UpdateDraftControls();
    }
    void UpdateDraftControls() {
        bool idle=!busy&&!closing&&pendingDraft==null&&queuedCompose==null&&activeCompose==null&&draftCleanupRoot==null;
        draftTranslate.Enabled=idle&&capture.Checked&&currentRoot!=null&&String.Equals(currentRoot,SelectedRoot,StringComparison.OrdinalIgnoreCase);draftOnly.Enabled=idle;
        draftCancel.Enabled=!closing&&(drafting||pendingDraft!=null||queuedCompose!=null);draftInput.Enabled=draftLanguage.Enabled=!drafting&&queuedCompose==null;
        draftCopy.Enabled=!closing&&!drafting&&draftPreview.TextLength>0;draftFill.Enabled=draftTranslate.Enabled&&gameReady&&draftPreview.TextLength>0;
    }
    void PublishReading() {if(initializing||currentRoot==null||!String.Equals(currentRoot,SelectedRoot,StringComparison.OrdinalIgnoreCase))return;try {RecordRevision(PublishRows(currentRoot,rows,capture.Checked),false);Say("阅读设置已保存，下次游戏自动刷新时生效。");}catch(Exception ex) {lastFailure=ex.Message;Say(ex.Message);UpdateHome();}}
    string SelectedRoot {get {return candidates.SelectedItem as string;}}
    string InstalledRoot {get {string root=SelectedRoot;if(root==null)return null;return File.Exists(Path.Combine(root,"data","Mods","Addons",Bridge.Folder+".install.json"))&&File.Exists(Path.Combine(Bridge.Addon(root),"cbreturn-owned.txt"))?root:null;}}
    void SetCandidates(IEnumerable<string> roots) {candidates.Items.Clear();foreach(string root in roots)candidates.Items.Add(root);if(candidates.Items.Count>0)candidates.SelectedIndex=0;UpdateHome();}
    async Task Discover() {
        if(discovering||busy||capture.Checked)return;discovering=true;SetBusy(false);
        try {string remembered=rememberedRoot;var found=await Task.Run(delegate {return GameDiscovery.FindCandidates(remembered);});if(!closing&&!IsDisposed)SetCandidates(found);}
        catch(Exception) {if(!closing)Say("自动查找未完成，请选择游戏文件夹。");}
        finally {discovering=false;if(!closing&&!IsDisposed)SetBusy(busy);}
    }
    void StartSelected() {
        if(busy||discovering||SelectedRoot==null)return;
        if(Provider=="deepseek"&&!DeepSeekSettings.ValidKey(key.Text.Trim())) {lastFailure="请粘贴 DeepSeek 密钥，或切换为免费翻译。";key.Focus();UpdateHome();return;}
        lastFailure=null;SetBusy(true);
        try {if(Provider=="deepseek")DeepSeekSettings.StoreKey(credentialsFile,key.Text.Trim(),rememberKey.Checked);AttachRoot(SelectedRoot);}
        catch(UnauthorizedAccessException) {lastFailure="游戏目录暂时无法写入，请检查目录权限后再开始。";Say(lastFailure);}
        catch(Exception ex) {lastFailure=ex.Message;Say("暂未完成安装："+ex.Message);}
        finally {initializing=false;SetBusy(false);UpdateDiagnostics();}
    }
    void UpdateHome() {
        if(homeState.Parent==null)return;legacyHint.Visible=SelectedRoot!=null&&File.Exists(Path.Combine(SelectedRoot,"data","Mods","Addons","ChatBridge","AddonDesc.(UIAddon).xdb"));legacyHint.Text="检测到旧 ChatBridge。请在游戏中停用它，避免同时显示两个设置窗口。";bool found=SelectedRoot!=null,installed=currentRoot!=null&&String.Equals(currentRoot,SelectedRoot,StringComparison.OrdinalIgnoreCase);
        finderHint.Text=discovering?"正在查找游戏…":found?"已找到游戏，下次自动选中":"没有找到时，选择含 bin 和 data 的游戏文件夹";
        start.Text=capture.Checked?"暂停翻译":InstalledRoot!=null?"开始翻译":"安装并开始翻译";
        if(discovering) {homeState.Text="正在寻找游戏";homeDetail.Text="通常只需几秒，找到后会显示在游戏位置中。";}
        else if(lastFailure!=null) {homeState.Text="还差一步";homeDetail.Text=lastFailure;}
        else if(!installed) {homeState.Text=!found?"先找到游戏":Provider=="deepseek"&&!DeepSeekSettings.ValidKey(key.Text.Trim())?"填好密钥就能开始":"准备好了";homeDetail.Text="点开始会自动安装插件。第一次请在游戏内启用 LB_Allods_ChatBridge。";}
        else if(!capture.Checked) {homeState.Text="已暂停";homeDetail.Text="点开始即可继续。游戏内设置会在下一次自动刷新时生效。";}
        else if(!gameReady) {homeState.Text="等待游戏连接";homeDetail.Text=(migratedLegacy?"旧版已迁移。请重启游戏，启用 ":"请在游戏插件管理中启用 ")+"LB_Allods_ChatBridge，并开启用户插件日志。";}
        else {homeState.Text=busy?"正在翻译…":"已连接 · 翻译运行中";homeDetail.Text=buffer.Count>0&&DateTime.UtcNow<next?TranslationServices.DisplayName(Provider)+" 正在排队，请求至少间隔 "+TranslationServices.MinimumIntervalSeconds(Provider)+" 秒；游戏每 "+refreshSeconds.Value+" 秒检查已有译文。":"使用 "+TranslationServices.DisplayName(Provider)+"；游戏每 "+refreshSeconds.Value+" 秒检查已有译文。在线翻译时间另计，阅读历史页时暂缓刷新。";}
        numbers.Text="已翻译  "+buffer.Translated+"    等待中  "+buffer.Count+Environment.NewLine+"已收到  "+buffer.Received+"    自动跳过  "+buffer.Filtered+(buffer.Dropped>0?Environment.NewLine+"消息较多，暂未排入 "+buffer.Dropped+" 条":"");if(lifetime!=null)lifetime.RefreshStatus();ReflowReading();
    }
    static void WrapLabels(Control parent) {foreach(Control control in parent.Controls) {if(control is Label||control is CheckBox) {var maximum=new Size(Math.Max(90,parent.ClientSize.Width-parent.Padding.Horizontal-control.Margin.Horizontal-8),0);if(control.MaximumSize!=maximum)control.MaximumSize=maximum;}if(control.HasChildren)WrapLabels(control);}}
    void ReflowReading() {if(reflowing||IsDisposed)return;reflowing=true;try {
        if(homeSplit!=null&&homeSplit.Width>0) {bool stacked=homeSplit.Width<790;if(stacked!=homeStacked) {homeStacked=stacked;homeSplit.SuspendLayout();homeSplit.ColumnStyles[0].Width=stacked?100:62;homeSplit.ColumnStyles[1].Width=stacked?0:38;homeSplit.SetCellPosition(homeRight,new TableLayoutPanelCellPosition(stacked?0:1,stacked?1:0));homeLeft.Margin=stacked?Padding.Empty:new Padding(0,0,16,0);homeSplit.ResumeLayout(true);}}
        WrapLabels(this);PerformLayout();
    }finally {reflowing=false;}}
    UiPreferences ReadPreferences() {
        try {string file=preferencesFile;if(file!=null&&!File.Exists(file))file=Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),"ChatBridgeReturn","preferences.json");if(file!=null&&File.Exists(file)&&new FileInfo(file).Length<32768)return new JavaScriptSerializer().Deserialize<UiPreferences>(File.ReadAllText(file))??new UiPreferences();}catch {}return new UiPreferences();
    }
    void SavePreferences() {if(initializing||preferencesFile==null)return;try {Directory.CreateDirectory(Path.GetDirectoryName(preferencesFile));Bridge.Atomic(preferencesFile,new JavaScriptSerializer().Serialize(new UiPreferences {FontSize=12,ReadingFontSize=(int)fontSize.Value,RefreshSeconds=(int)refreshSeconds.Value,SettingsRevision=settingsRevision,Provider=Provider,GameLanguage=SelectedGameLanguage,QueueLimit=200,HiddenChannels=new int[0],GameRoot=rememberedRoot}));}catch(Exception ex) {Say("本机偏好未保存："+ex.Message);}}
    void Say(string text) {if(closing)return;if(status.TextLength>24000)status.Text=status.Text.Substring(status.TextLength-12000);status.AppendText(DateTime.Now.ToString("HH:mm:ss")+"  "+text+Environment.NewLine);}
    void SetBusy(bool value) {busy=value;choose.Enabled=scan.Enabled=candidates.Enabled=!value&&!discovering&&!capture.Checked;uninstall.Enabled=!value&&InstalledRoot!=null&&!capture.Checked;serviceTest.Enabled=!value&&!capture.Checked;UpdateDraftControls();key.Enabled=rememberKey.Enabled=providerChoice.Enabled=!value&&!capture.Checked;start.Enabled=capture.Checked||(!value&&!discovering);UpdateHome();}
    void AttachRoot(string selected) {
        queuedCompose=activeCompose=null;composeStatus=null;composeStatusRoot=null;composePublishPending=false;
        string root=Bridge.Root(selected);bool legacy=Directory.Exists(Path.Combine(root,"data","Mods","Addons","ChatBridgeReturn"));Bridge.Install(root);migratedLegacy=legacy&&!Directory.Exists(Path.Combine(root,"data","Mods","Addons","ChatBridgeReturn"));var saved=Bridge.ReadRows(root);
        tail.Attach(Path.Combine(root,"Personal","Logs","mods.txt"));string revision=PublishRows(root,saved,true);
        rows.Clear();rows.AddRange(saved);foreach(Row previous in saved)buffer.OrderSequence=Math.Max(buffer.OrderSequence,previous.order);currentRoot=rememberedRoot=root;gameReady=false;buffer.ClearQueue();initializing=true;capture.Checked=true;initializing=false;RecordRevision(revision,true);SavePreferences();SetBusy(false);
        Say(migratedLegacy?"旧版已迁移并保留译文，请重启游戏后启用 LB_Allods_ChatBridge。":"安装已就绪，等待游戏内启用 LB_Allods_ChatBridge。");
    }
    void SelectRoot() {if(busy||capture.Checked)return;using(var dialog=new FolderBrowserDialog()) {dialog.Description="选择巫师之怒的游戏文件夹，里面应有 bin 和 data。";dialog.ShowNewFolderButton=false;if(SelectedRoot!=null)dialog.SelectedPath=SelectedRoot;if(dialog.ShowDialog(this)!=DialogResult.OK)return;string selected=GameDiscovery.NormalizeCandidate(dialog.SelectedPath);if(selected==null) {lastFailure="所选文件夹中没有找到游戏，请选择含 bin 和 data 的安装位置。";UpdateHome();return;}SetCandidates(new[]{selected});}}
    void OptionsChanged() {if(initializing||currentRoot==null)return;try {if(!capture.Checked)buffer.ClearQueue();RecordRevision(PublishRows(currentRoot,rows,capture.Checked),true);gameReady=false;lastFailure=null;Say(capture.Checked?"已开始，等待游戏自动更新。":"已暂停在线翻译；游戏内正文记录在下次刷新后停止。");SetBusy(busy);UpdateDiagnostics();}catch(Exception ex) {lastFailure=ex.Message;Say(ex.Message);UpdateHome();}}
    void Remove() {string root=InstalledRoot;if(root==null)return;if(MessageBox.Show(this,"请先在游戏内停用 LB_Allods_ChatBridge。卸载后会保留可恢复副本；从旧版迁移的安装可恢复原目录。继续？","卸载插件",MessageBoxButtons.YesNo,MessageBoxIcon.Question)!=DialogResult.Yes)return;try {Bridge.Remove(root);initializing=true;capture.Checked=false;initializing=false;currentRoot=rememberedRoot=null;gameReady=false;buffer.ClearQueue();SavePreferences();SetBusy(false);Say("插件已卸载，文件已保留在恢复副本中。");MessageBox.Show(this,"已卸载，原文件保留在游戏插件目录下的恢复副本中。","卸载完成",MessageBoxButtons.OK,MessageBoxIcon.Information);}catch(Exception ex) {lastFailure=ex.Message;Say(ex.Message);UpdateHome();}}
    void CancelRequest() {if(activeRequest!=null)try {activeRequest.Cancel();}catch(ObjectDisposedException) {}}
    async Task TestService() {
        if(busy||capture.Checked)return;
        if(TranslationServices.RequiresKey(Provider)&&!DeepSeekSettings.ValidKey(key.Text.Trim())) {lastFailure="先填写 DeepSeek 密钥，或切换免费翻译。";tabs.SelectedIndex=0;UpdateHome();return;}
        SetBusy(true);
        using(var request=new System.Threading.CancellationTokenSource()) {
            activeRequest=request;
            try {var watch=System.Diagnostics.Stopwatch.StartNew();string translated=await TranslationServices.Translate("Hello, traveler. Your adventure begins here.",Provider,key.Text.Trim(),request.Token);watch.Stop();if(closing)return;lastFailure=null;Say("所选翻译服务示例测试成功，用时 "+watch.Elapsed.TotalSeconds.ToString("0.0")+" 秒。");MessageBox.Show(this,TranslationServices.DisplayName(Provider)+"：本次示例用时 "+watch.Elapsed.TotalSeconds.ToString("0.0")+" 秒"+Environment.NewLine+translated+Environment.NewLine+"单次结果仅供参考，实际聊天可能需要排队。","翻译测试",MessageBoxButtons.OK,MessageBoxIcon.Information);}
            catch(OperationCanceledException) {}
            catch(Exception ex) {if(!closing) {lastFailure=ex.Message;Say(ex.Message);tabs.SelectedIndex=0;}}
            finally {if(Object.ReferenceEquals(activeRequest,request))activeRequest=null;if(!closing) {SyncProviderCooldown();SetBusy(false);}}
        }
    }
    async Task Process(Row row) {
        if(row==null||closing)return;SetBusy(true);string root=currentRoot;int epoch=captureEpoch;string exact;if(!GameGlossary.TryTranslateExact(row.original,out exact))next=DateTime.UtcNow.AddSeconds(TranslationServices.MinimumIntervalSeconds(Provider));
        using(var request=new System.Threading.CancellationTokenSource()) {
            activeRequest=request;
            try {Say("正在翻译外文…");row.chinese=await TranslationServices.Translate(row.original,Provider,key.Text.Trim(),request.Token);if(closing||root!=currentRoot)return;
                if(row.automatic&&!CanPublishAutomatic(epoch,row.channel)) {buffer.Paused++;return;}
                if(row.order<=0)row.order=++buffer.OrderSequence;
                var candidateRows=new List<Row>(rows);candidateRows.Add(row);candidateRows.Sort(delegate(Row a,Row b) {return a.order.CompareTo(b.order);});if(candidateRows.Count>Bridge.MaximumHistoryRows)candidateRows.RemoveAt(0);
                string revision=PublishRows(root,candidateRows,capture.Checked);rows.Clear();rows.AddRange(candidateRows);RecordRevision(revision,false);buffer.Translated++;lastFailure=null;Say("译文已送到游戏，等待自动更新。");
            }catch(OperationCanceledException) {}
            catch(Exception ex) {ProcessFailure(row,epoch,root,ex);}
            finally {if(Object.ReferenceEquals(activeRequest,request))activeRequest=null;if(!closing) {SyncProviderCooldown();SetBusy(false);UpdateDiagnostics();}}
        }
    }
    async Task DraftToGame(bool fillGame=true,ComposeRequest origin=null) {
        if(busy||closing||pendingDraft!=null||draftCleanupRoot!=null)return;
        string input,language=origin==null?SelectedGameLanguage:origin.Language;
        try {input=ComposeRequest.ValidateInput(origin==null?draftInput.Text:origin.Input);}catch(IOException ex) {draftState.Text=ex.Message;return;}
        if(fillGame&&(currentRoot==null||InstalledRoot==null||!capture.Checked||!String.Equals(currentRoot,SelectedRoot,StringComparison.OrdinalIgnoreCase))) {draftState.Text="请先安装并开始翻译，或选择仅翻译预览。";return;}
        if(fillGame&&!gameReady) {draftState.Text="正在等待游戏连接，请确认插件和用户插件日志已开启。";return;}
        if(TranslationServices.RequiresKey(Provider)&&!DeepSeekSettings.ValidKey(key.Text.Trim())) {draftState.Text="请先填写 DeepSeek 密钥，或切换免费服务。";tabs.SelectedIndex=0;return;}
        string root=currentRoot;int epoch=captureEpoch;drafting=true;draftPreview.Clear();SetBusy(true);
        using(var request=new System.Threading.CancellationTokenSource()) {
            activeRequest=request;request.CancelAfter(120000);
            try {
                draftState.Text="正在翻译为"+GameLanguageName(language)+"…";if(origin!=null)SetComposeState(origin,"processing",draftState.Text);
                string translated=await TranslationServices.TranslateToGame(input,Provider,key.Text.Trim(),language,request.Token);request.Token.ThrowIfCancellationRequested();
                if(closing||root!=currentRoot||epoch!=captureEpoch||(fillGame&&!capture.Checked))return;
                previewLanguage=language;draftPreview.Text=TranslationServices.ValidateGameDraft(translated,language);
                if(fillGame) {if(origin!=null)SetComposeState(origin,"ready","译文就绪：请打开原生聊天栏，随后自动填入。",false);QueueDraft(translated,language,origin==null?null:origin.Id);}
                else draftState.Text="译文已就绪，可复制，或连接游戏后填入。";
            }
            catch(OperationCanceledException) {if(!closing) {draftState.Text=origin==null&&queuedCompose!=null?"游戏内中文发言已排队，等待翻译服务…":"已取消或翻译超时，请重试。";if(origin!=null&&composeStatus!=null&&composeStatus.State!="cancelled")SetComposeState(origin,"failed",draftState.Text);}}
            catch(Exception ex) {if(!closing) {draftState.Text=ex.Message;Say(ex.Message);if(origin!=null)SetComposeState(origin,"failed","翻译或填入失败，请在助手查看详情、复制译文或重试。");var providerError=ex as DeepSeekException;if(providerError!=null&&providerError.Status==429)next=DateTime.UtcNow.AddSeconds(Math.Max(30,TranslationServices.MinimumIntervalSeconds(Provider)));}}
            finally {drafting=false;if(Object.ReferenceEquals(activeRequest,request))activeRequest=null;if(origin!=null&&Object.ReferenceEquals(activeCompose,origin))activeCompose=null;if(!closing) {SyncProviderCooldown();SetBusy(false);UpdateDiagnostics();}}
        }
    }
    void SyncProviderCooldown() {DateTime allowed=TranslationServices.NextAvailableAt(Provider);if(allowed>next)next=allowed;}
    bool CanPublishAutomatic(int epoch,int channel) {return capture.Checked&&epoch==captureEpoch&&buffer.AcceptsChannel(channel);}
    void ProcessFailure(Row row,int epoch,string root,Exception ex) {
        if(closing||root!=currentRoot)return;if(row.automatic&&!CanPublishAutomatic(epoch,row.channel)) {buffer.Paused++;return;}
        var provider=ex as DeepSeekException;if(provider!=null&&(provider.Status==401||provider.Status==402)) {capture.Checked=false;lastFailure=ex.Message;Say(ex.Message);return;}
        if(provider!=null&&provider.Status==429)next=DateTime.UtcNow.AddSeconds(Math.Max(30,TranslationServices.MinimumIntervalSeconds(Provider)));
        lastFailure=ex.Message;Say(ex.Message);if(row.automatic)buffer.Retry(row);
    }
    void RecordRevision(string revision,bool reset) {if(reset) {activeRevisions.Clear();revisionOrder.Clear();confirmedRevision=null;}publishedRevision=revision;if(activeRevisions.Add(revision))revisionOrder.Enqueue(revision);if(revisionOrder.Count>128)activeRevisions.Remove(revisionOrder.Dequeue());}
    bool IsActiveRevision(string revision) {return activeRevisions.Contains(revision)||String.Equals(confirmedRevision,revision,StringComparison.Ordinal);}
    bool CaptureBelongsToCurrentRun(CaptureEvent item) {if(item.Id==null)return false;var session=Regex.Match(item.Id,@"^([a-zA-Z0-9]+)-\d+:\d+$");return session.Success&&IsActiveRevision(session.Groups[1].Value);}
    async Task Tick() {
        if(currentRoot==null||reading||closing)return;reading=true;
        try {foreach(string line in tail.Read()) {ObserveDraftReceipt(line);ObserveCompose(line);CaptureEvent item;if(CaptureProtocol.TryRead(line,out item)) {if(CaptureBelongsToCurrentRun(item))buffer.Observe(item,capture.Checked);continue;}
            var ready=Regex.Match(line,@"CBRETURN\|CAPTURE_READY\|([a-zA-Z0-9]+)-\d+");if(capture.Checked&&ready.Success&&IsActiveRevision(ready.Groups[1].Value)) {confirmedRevision=ready.Groups[1].Value;gameReady=true;lastGameSeenUtc=DateTime.UtcNow;}
            var heartbeat=Regex.Match(line,@"CBRETURN\|HEARTBEAT\|([a-zA-Z0-9]+)\|([01])");if(capture.Checked&&heartbeat.Success&&IsActiveRevision(heartbeat.Groups[1].Value)&&heartbeat.Groups[2].Value=="1") {confirmedRevision=heartbeat.Groups[1].Value;gameReady=true;lastGameSeenUtc=DateTime.UtcNow;}
            if(line.Contains("CBRETURN|CAPTURE_ERROR")||line.Contains("CBRETURN|REFRESH_FAILED"))if((DateTime.UtcNow-lastWarning).TotalSeconds>10) {Say("游戏插件暂未完成采集或刷新，请查看游戏内状态。");lastWarning=DateTime.UtcNow;}
        }if(gameReady&&(DateTime.UtcNow-lastGameSeenUtc).TotalSeconds>35)gameReady=false;UpdateDiagnostics();}
        catch(IOException ex) {if((DateTime.UtcNow-lastWarning).TotalSeconds>10) {lastFailure="暂未读到游戏日志，请检查用户插件日志是否开启。";Say(lastFailure+ex.Message);lastWarning=DateTime.UtcNow;UpdateHome();}}finally {reading=false;}
        ExpireDraft();RetryDraftCleanup();if(composePublishPending)PublishCompose();
        if(queuedCompose!=null) {
            ComposeRequest compose=queuedCompose;
            if(!capture.Checked||compose.Root!=currentRoot||compose.Epoch!=captureEpoch) {CancelCompose("游戏连接已切换，请重新点击翻译。");PublishCompose();}
            else if((DateTime.UtcNow-compose.ReceivedUtc).TotalSeconds>=120) {queuedCompose=null;SetComposeState(compose,"failed","等待翻译超时，请重试或切换服务。");UpdateDraftControls();}
            else if(!busy&&DateTime.UtcNow>=next&&pendingDraft==null&&draftCleanupRoot==null&&gameReady) {
                queuedCompose=null;activeCompose=compose;await DraftToGame(true,compose);
                if(Object.ReferenceEquals(activeCompose,compose)) {activeCompose=null;SetComposeState(compose,"failed",draftState.Text);UpdateDraftControls();}
            }
        }
        if(!busy&&queuedCompose==null&&activeCompose==null&&capture.Checked&&buffer.Count>0) {Row queued=DateTime.UtcNow>=next?buffer.Take():buffer.TakeMatching(delegate(Row candidate) {string exact;return GameGlossary.TryTranslateExact(candidate.original,out exact);});if(queued!=null)await Process(queued);}
    }
    void UpdateDiagnostics() {UpdateHome();UpdateDraftControls();}
    void BackgroundFixture(string draftFile) {
        string id=pendingDraft.Id,before=File.ReadAllText(draftFile);int epoch=captureEpoch;
        var request=new System.Threading.CancellationTokenSource();activeRequest=request;bool timerWasEnabled=timer.Enabled;timer.Start();
        try {
            lifetime.ClosePrompt=delegate {return CloseDecision.Background;};
            if(lifetime.TryCloseForTest(CloseReason.UserClosing)||!lifetime.IsBackground||Visible||ShowInTaskbar||closing||!timer.Enabled||!capture.Checked||captureEpoch!=epoch||request.IsCancellationRequested||pendingDraft==null||pendingDraft.Id!=id||File.ReadAllText(draftFile)!=before)throw new InvalidOperationException("Background close stopped translation, cancelled a request or altered a pending draft.");
            lifetime.Restore();lifetime.ClosePrompt=delegate {return CloseDecision.Cancel;};
            if(lifetime.TryCloseForTest(CloseReason.UserClosing)||!Visible||!ShowInTaskbar||lifetime.IsBackground||closing||!timer.Enabled||!capture.Checked||captureEpoch!=epoch||request.IsCancellationRequested||pendingDraft.Id!=id||File.ReadAllText(draftFile)!=before)throw new InvalidOperationException("Cancel close changed active translation or pending input.");
            activeRequest=null;lifetime.MinimizeToTray();long translated=buffer.Translated;DateTime previousNext=next;next=DateTime.UtcNow.AddSeconds(45);
            buffer.Observe(new CaptureEvent {Id="background-local-100",Channel=2,Row=new Row {original="DPS"}},true);Tick().GetAwaiter().GetResult();next=previousNext;
            if(!lifetime.IsBackground||!timer.Enabled||buffer.Translated!=translated+1||pendingDraft==null||pendingDraft.Id!=id||!File.ReadAllText(draftFile).Contains(id))throw new InvalidOperationException("Background no longer translates or preserves a waiting draft.");
            lifetime.Restore();if(!Visible||!ShowInTaskbar||WindowState==FormWindowState.Minimized||lifetime.IsBackground||request.IsCancellationRequested)throw new InvalidOperationException("Background restoration failed.");
        }finally {if(Object.ReferenceEquals(activeRequest,request))activeRequest=null;request.Dispose();if(!timerWasEnabled)timer.Stop();lifetime.ClosePrompt=null;lifetime.Restore();}
    }
    void ComposeFixture(string log,string root,string draftFile,string directory,string stem) {
        string id=Guid.NewGuid().ToString("N"),revision=publishedRevision;
        string wire="CBRETURN|COMPOSE|"+id+"|en|"+revision+"|"+Bridge.HexDraft("123456");
        SetBusy(true);File.AppendAllText(log,wire+"\n");Tick().GetAwaiter().GetResult();
        if(queuedCompose==null||queuedCompose.Id!=id||composeStatus.State!="queued"||pendingDraft!=null)throw new Exception("Busy game input was lost or translated early.");
        next=DateTime.UtcNow.AddSeconds(45);SetBusy(false);Tick().GetAwaiter().GetResult();
        if(queuedCompose==null||pendingDraft!=null)throw new Exception("Compose skipped provider cooldown.");
        next=DateTime.MinValue;Tick().GetAwaiter().GetResult();
        if(pendingDraft==null||pendingDraft.Language!="en"||draftPreview.Text!="123456"||composeStatus.State!="ready"||queuedCompose!=null||activeCompose!=null)throw new Exception("Game-origin request did not reach translated draft.");
        string waitingDraft=pendingDraft.Id,waitingRevision=publishedRevision;DateTime waitingExpiry=pendingDraftExpiresUtc;
        ObserveDraftReceipt("CBRETURN|DRAFT_WAITING|"+waitingDraft);
        if(pendingDraft==null||pendingDraft.Id!=waitingDraft||pendingDraftComposeId!=id||pendingDraftExpiresUtc!=waitingExpiry||publishedRevision!=waitingRevision||composeStatus.State!="ready"||!draftCancel.Enabled||!draftState.Text.Contains("Enter")||!composeStatus.Message.Contains("原生聊天栏"))throw new Exception("Waiting for native chat consumed, republished or completed a ready game draft.");
        string payload=File.ReadAllText(draftFile);if(!payload.Contains("composeRequestId=\""+id+"\"")||!payload.Contains("composeState=\"ready\"")||!payload.Contains("composeInputGbk=\"313233343536\""))throw new Exception("Compose correlation or source restore missing.");
        File.AppendAllText(log,wire+"\n");Tick().GetAwaiter().GetResult();if(queuedCompose!=null)throw new Exception("Game request replay was accepted.");
        ObserveDraftReceipt("CBRETURN|DRAFT_APPLIED|"+pendingDraft.Id);if(pendingDraft!=null||composeStatus.State!="complete"||File.ReadAllText(draftFile).Contains("draftGbk"))throw new Exception("Compose receipt did not finalize and clean draft.");
        QueueDraft("Previous standalone draft","en");string supersededDraft=pendingDraft.Id;id=Guid.NewGuid().ToString("N");next=DateTime.UtcNow.AddSeconds(45);
        ObserveCompose("CBRETURN|COMPOSE|"+id+"|en|"+publishedRevision+"|"+Bridge.HexDraft("234567"));
        if(queuedCompose==null||queuedCompose.Id!=id||composeStatus.Id!=id||composeStatus.State!="queued"||pendingDraft!=null||draftCleanupRoot!=null||File.ReadAllText(draftFile).Contains("draftGbk"))throw new Exception("Game input did not supersede standalone pending draft.");
        string queuedMessage=draftState.Text;ObserveDraftReceipt("CBRETURN|DRAFT_WAITING|"+supersededDraft);ObserveDraftReceipt("CBRETURN|DRAFT_APPLIED|"+supersededDraft);
        if(queuedCompose==null||queuedCompose.Id!=id||composeStatus.State!="queued"||draftState.Text!=queuedMessage)throw new Exception("Old standalone receipt changed or completed queued game input.");
        next=DateTime.MinValue;Tick().GetAwaiter().GetResult();
        if(pendingDraft==null||pendingDraftComposeId!=id||draftPreview.Text!="234567"||composeStatus.State!="ready")throw new Exception("Replacement game input did not produce its own draft.");
        string replacementDraft=pendingDraft.Id;ObserveDraftReceipt("CBRETURN|DRAFT_APPLIED|"+supersededDraft);
        if(pendingDraft==null||pendingDraft.Id!=replacementDraft||composeStatus.State!="ready")throw new Exception("Old standalone receipt completed replacement game draft.");
        ObserveCompose("CBRETURN|COMPOSE|"+Guid.NewGuid().ToString("N")+"|en|"+publishedRevision+"|"+Bridge.HexDraft("345678"));
        if(pendingDraft==null||pendingDraft.Id!=replacementDraft||pendingDraftComposeId!=id||composeStatus.Id!=id||queuedCompose!=null)throw new Exception("New game request replaced another game-origin pending draft.");
        ObserveDraftReceipt("CBRETURN|DRAFT_APPLIED|"+replacementDraft);if(pendingDraft!=null||composeStatus.State!="complete")throw new Exception("Replacement game receipt did not complete.");

        var interruptedDraft=new System.Threading.CancellationTokenSource();activeRequest=interruptedDraft;drafting=true;SetBusy(true);id=Guid.NewGuid().ToString("N");
        try {
            ObserveCompose("CBRETURN|COMPOSE|"+id+"|en|"+publishedRevision+"|"+Bridge.HexDraft("456789"));
            if(!interruptedDraft.IsCancellationRequested||queuedCompose==null||queuedCompose.Id!=id||composeStatus.State!="queued"||pendingDraft!=null||activeRequest!=interruptedDraft)throw new Exception("Game input did not cancel and wait for standalone translation.");
            Tick().GetAwaiter().GetResult();if(queuedCompose==null||queuedCompose.Id!=id||pendingDraft!=null||!busy||!drafting)throw new Exception("Replacement game input started before cancelled translation exited.");
        }finally {drafting=false;if(Object.ReferenceEquals(activeRequest,interruptedDraft))activeRequest=null;interruptedDraft.Dispose();SetBusy(false);}
        next=DateTime.MinValue;Tick().GetAwaiter().GetResult();
        if(pendingDraft==null||pendingDraftComposeId!=id||draftPreview.Text!="456789"||composeStatus.State!="ready")throw new Exception("Game input was lost after standalone translation cancellation.");
        ObserveDraftReceipt("CBRETURN|DRAFT_APPLIED|"+pendingDraft.Id);

        QueueDraft("Standalone draft before cleanup failure","en");supersededDraft=pendingDraft.Id;id=Guid.NewGuid().ToString("N");next=DateTime.UtcNow.AddSeconds(45);
        string composeCleanupFile=draftFile+".compose-cleanup-fixture";File.Move(draftFile,composeCleanupFile);Directory.CreateDirectory(draftFile);
        try {
            ObserveCompose("CBRETURN|COMPOSE|"+id+"|en|"+publishedRevision+"|"+Bridge.HexDraft("567890"));
            if(pendingDraft!=null||draftCleanupRoot!=root||queuedCompose==null||queuedCompose.Id!=id||composeStatus.Id!=id||composeStatus.State!="queued"||!composePublishPending||!draftCancel.Enabled)throw new Exception("Failed cleanup lost replacement game request or cancel action.");
            ObserveDraftReceipt("CBRETURN|DRAFT_APPLIED|"+supersededDraft);Tick().GetAwaiter().GetResult();
            if(pendingDraft!=null||draftCleanupRoot!=root||queuedCompose==null||queuedCompose.Id!=id||composeStatus.State!="queued")throw new Exception("Blocked cleanup consumed replacement game input.");
        }finally {Directory.Delete(draftFile);File.Move(composeCleanupFile,draftFile);}
        next=DateTime.MinValue;Tick().GetAwaiter().GetResult();
        if(draftCleanupRoot!=null||composePublishPending||pendingDraft==null||pendingDraftComposeId!=id||draftPreview.Text!="567890"||composeStatus.State!="ready")throw new Exception("Recovered cleanup did not resume replacement game input.");
        replacementDraft=pendingDraft.Id;ObserveDraftReceipt("CBRETURN|DRAFT_APPLIED|"+supersededDraft);
        if(pendingDraft==null||pendingDraft.Id!=replacementDraft||composeStatus.State!="ready")throw new Exception("Old receipt completed game input after cleanup retry.");
        ObserveDraftReceipt("CBRETURN|DRAFT_APPLIED|"+replacementDraft);if(pendingDraft!=null||composeStatus.State!="complete"||File.ReadAllText(draftFile).Contains("draftGbk"))throw new Exception("Retried game input did not complete and clean its draft.");

        draftInput.Text="大家好，队伍还有位置吗？";draftLanguage.SelectedIndex=1;QueueDraft("Hello! Is there still room in the group?","en");
        draftLanguage.SelectedIndex=0;if(CopyableDraft()!="Hello! Is there still room in the group?")throw new Exception("Preview language changed with selection.");
        ObserveDraftReceipt("CBRETURN|DRAFT_APPLIED|"+pendingDraft.Id);if(!draftState.Text.Contains("英语"))throw new Exception("English draft receipt used Russian UI text.");
        draftLanguage.SelectedIndex=1;tabs.SelectedIndex=1;CaptureImage(Path.Combine(directory,stem+"-compose-english.png"));
        capture.Checked=false;if(!draftCopy.Enabled||CopyableDraft()!="Hello! Is there still room in the group?")throw new Exception("Copy depends on game capture.");capture.Checked=true;
        next=DateTime.UtcNow.AddSeconds(45);id=Guid.NewGuid().ToString("N");
        File.AppendAllText(log,"CBRETURN|COMPOSE|"+id+"|ru|"+publishedRevision+"|"+Bridge.HexDraft("你好，寻找队伍。")+"\n");Tick().GetAwaiter().GetResult();
        if(queuedCompose==null)throw new Exception("Queued Chinese compose missing.");
        ObserveCompose("CBRETURN|COMPOSE_CANCEL|"+Guid.NewGuid().ToString("N")+"|"+publishedRevision);if(queuedCompose==null)throw new Exception("Unrelated cancel removed request.");
        ObserveCompose("CBRETURN|COMPOSE_CANCEL|"+id+"|"+publishedRevision);if(queuedCompose!=null||composeStatus.State!="cancelled")throw new Exception("Game-side compose cancel failed.");
        id=Guid.NewGuid().ToString("N");ObserveCompose("CBRETURN|COMPOSE|"+id+"|ru|"+publishedRevision+"|"+Bridge.HexDraft("请等我一下"));queuedCompose.ReceivedUtc=DateTime.UtcNow.AddSeconds(-121);Tick().GetAwaiter().GetResult();
        if(queuedCompose!=null||composeStatus.State!="failed")throw new Exception("Queued request timeout failed.");
        id=Guid.NewGuid().ToString("N");ObserveCompose("CBRETURN|COMPOSE|"+id+"|en|oldRevision|313233");if(queuedCompose!=null)throw new Exception("Stale compose revision accepted.");
        id=Guid.NewGuid().ToString("N");ObserveCompose("CBRETURN|COMPOSE|"+id+"|en|"+publishedRevision+"|81");if(composeStatus.Id!=id||composeStatus.State!="failed"||pendingDraft!=null)throw new Exception("Bad encoding did not report compose failure.");
        id=Guid.NewGuid().ToString("N");revision=publishedRevision;wire="CBRETURN|COMPOSE|"+id+"|en|"+revision+"|313233";ObserveCompose(wire);
        if(queuedCompose==null)throw new Exception("Pre-pause compose missing.");capture.Checked=false;
        if(queuedCompose!=null||composeStatus.State!="cancelled")throw new Exception("Pause retained compose.");capture.Checked=true;ObserveCompose(wire);
        if(queuedCompose!=null)throw new Exception("Paused request replayed after restart.");
        next=DateTime.MinValue;
        Console.WriteLine("PASS: game-origin CP936 compose through logs, busy/cooldown queue, standalone pending/in-flight takeover, cleanup-failure retry, native-chat waiting without completion, stale-receipt rejection, target-aware draft/copy cache, source echo, exact receipt, dedupe, bad encoding reply, stale revision, game cancel, timeout and pause; no provider/game/clipboard operations");
    }
    public void CaptureFixture(string file) {
        Theme.RunPaintTests();
        string temporary=Path.Combine(Path.GetTempPath(),"lb-modern-ui-"+Guid.NewGuid().ToString("N"));
        try {
            Directory.CreateDirectory(Path.Combine(temporary,"bin"));Directory.CreateDirectory(Path.Combine(temporary,"data"));File.WriteAllText(Path.Combine(temporary,"bin","AOgame.exe"),"INERT UI FIXTURE");SetCandidates(new[]{temporary});Show();ReflowReading();Application.DoEvents();CaptureImage(file);
            if(capture.Checked||currentRoot!=null||Directory.Exists(Bridge.Addon(temporary)))throw new InvalidOperationException("Opening UI must not install or capture.");
            if(!draftInput.ReadOnly||draftTranslate.Parent!=null||draftOnly.Parent!=null||draftLanguage.Parent!=null||tabs.TabPages[1].Text!="交流状态")throw new InvalidOperationException("Duplicate EXE editor remained visible or game source is editable.");
            if(Provider!=TranslationServices.DefaultProvider||keyArea.Visible)throw new InvalidOperationException("Free translation must be the no-key default.");
            draftLanguage.SelectedIndex=1;draftInput.Text="12345";DraftToGame(false).GetAwaiter().GetResult();
            if(currentRoot!=null||draftPreview.Text!="12345"||!draftCopy.Enabled||CopyableDraft()!="12345"||draftFill.Enabled)throw new Exception("Standalone translate/copy required a game connection.");draftLanguage.SelectedIndex=0;draftPreview.Clear();UpdateDraftControls();
            foreach(string provider in TranslationServices.ProviderIds) {SelectProvider(provider);Application.DoEvents();if(Provider!=provider||keyArea.Visible!=TranslationServices.RequiresKey(provider)||providerHint.Text!=TranslationServices.Description(provider))throw new InvalidOperationException("Provider selection lost its description or key visibility.");}
            SelectProvider(TranslationServices.DeepSeekProvider);start.PerformClick();if(Directory.Exists(Bridge.Addon(temporary)))throw new InvalidOperationException("DeepSeek missing key must not install or capture.");
            next=DateTime.UtcNow.AddSeconds(46);SelectProvider(TranslationServices.DefaultProvider);if(next!=DateTime.MinValue)throw new InvalidOperationException("Changing service kept another provider cooldown.");start.PerformClick();Application.DoEvents();
            if(!capture.Checked||!auto.Checked||gameReady||currentRoot!=temporary)throw new InvalidOperationException("One-click start did not install and wait for game.");
            string directory=Path.GetDirectoryName(Path.GetFullPath(file)),stem=Path.GetFileNameWithoutExtension(file);CaptureImage(Path.Combine(directory,stem+"-installed.png"));
            string log=Path.Combine(temporary,"Personal","Logs","mods.txt");Directory.CreateDirectory(Path.GetDirectoryName(log));File.WriteAllText(log,"CBRETURN|CAPTURE_READY|oldRevision-1\n");Tick().GetAwaiter().GetResult();if(gameReady)throw new InvalidOperationException("Old game session reported ready.");
            File.AppendAllText(log,"CBRETURN|CAPTURE_READY|"+publishedRevision+"-1\n");Tick().GetAwaiter().GetResult();if(!gameReady)throw new InvalidOperationException("Current game session not detected.");
            File.AppendAllText(log,"CBRETURN|CHAT2|oldRevision-1|1|2||68656C6C6F\n");Tick().GetAwaiter().GetResult();if(buffer.Received!=0)throw new InvalidOperationException("Legacy in-memory addon entered current translation queue.");
            lastGameSeenUtc=DateTime.UtcNow.AddSeconds(-40);Tick().GetAwaiter().GetResult();if(gameReady)throw new InvalidOperationException("Stale connection did not expire.");
            string loadedRevision=publishedRevision;for(int i=0;i<130;i++)RecordRevision("fixture"+i,false);File.AppendAllText(log,"CBRETURN|HEARTBEAT|"+loadedRevision+"|1\n");Tick().GetAwaiter().GetResult();if(!gameReady)throw new InvalidOperationException("Confirmed game revision expired during extended reading.");
            next=DateTime.UtcNow.AddSeconds(46);DateTime cooldown=next;long translatedBefore=buffer.Translated;
            buffer.Observe(new CaptureEvent {Id="cooldown-remote",Channel=2,Row=new Row {original="An untranslated quest sentence"}},true);buffer.Observe(new CaptureEvent {Id="cooldown-local",Channel=2,Row=new Row {original="DPS"}},true);
            Tick().GetAwaiter().GetResult();if(buffer.Translated!=translatedBefore+1||buffer.Count!=1||next!=cooldown)throw new InvalidOperationException("Local glossary blocked by cooldown or reset remote rate limit.");buffer.ClearQueue();
            long olderOrder=++buffer.OrderSequence,newerOrder=++buffer.OrderSequence;
            Process(new Row {original="DPS",channel=77,automatic=true,order=newerOrder}).GetAwaiter().GetResult();
            Process(new Row {original="хил",channel=-2,automatic=true,order=olderOrder}).GetAwaiter().GetResult();
            if(rows.Count<2||rows[rows.Count-2].order!=olderOrder||rows[rows.Count-1].order!=newerOrder||rows[rows.Count-2].channel!=-2||rows[rows.Count-1].channel!=77)throw new InvalidOperationException("Completion order replaced original chat order or channel.");
            var orderedHistory=Bridge.ReadRows(temporary);if(orderedHistory.Count!=rows.Count||orderedHistory[orderedHistory.Count-2].id!=rows[rows.Count-2].id||orderedHistory[orderedHistory.Count-1].id!=rows[rows.Count-1].id)throw new InvalidOperationException("Ordered history lost stable message identifiers.");
            string fixtureData=Path.Combine(Bridge.Addon(temporary),"Initial.lua"),savedData=fixtureData+".retry-fixture";int beforeFailedPublish=rows.Count;long beforeFailedTranslated=buffer.Translated;
            var retryRow=new Row {original="DPS",channel=77,automatic=true,order=++buffer.OrderSequence};
            File.Move(fixtureData,savedData);Directory.CreateDirectory(fixtureData);
            try {Process(retryRow).GetAwaiter().GetResult();if(rows.Count!=beforeFailedPublish||buffer.Translated!=beforeFailedTranslated||buffer.Count!=1)throw new InvalidOperationException("Failed publish committed or lost a chat row.");}
            finally {Directory.Delete(fixtureData);File.Move(savedData,fixtureData);}
            string retryId=retryRow.id;Process(buffer.Take()).GetAwaiter().GetResult();
            if(rows.Count!=beforeFailedPublish+1||buffer.Translated!=beforeFailedTranslated+1||buffer.Count!=0||retryRow.id!=retryId||Bridge.ReadRows(temporary).FindAll(delegate(Row candidate) {return candidate.id==retryId;}).Count!=1)throw new InvalidOperationException("Publish retry duplicated a message or changed its stable id.");
            CaptureImage(Path.Combine(directory,stem+"-connected.png"));
            tabs.SelectedIndex=1;draftInput.Text="大家好，队伍还有位置吗？";QueueDraft("Привет! В группе ещё есть место?");string draftId=pendingDraft.Id;string draftFile=Path.Combine(Bridge.Addon(temporary),"Initial.lua");
            string draftPayload=File.ReadAllText(draftFile);if(!draftPayload.Contains("gameEncoding=936,draftRevision=\""+draftId+"\",draftGbk=\""+Bridge.HexDraft(draftPreview.Text)+"\"")||(!draftState.Text.Contains("Enter")||!draftState.Text.Contains("原生聊天栏"))||draftTranslate.Enabled||!draftCancel.Enabled)throw new InvalidOperationException("Draft payload or pending UI contract failed.");
            PublishReading();Process(new Row {original="DPS",channel=2,automatic=true,order=++buffer.OrderSequence}).GetAwaiter().GetResult();if(!File.ReadAllText(draftFile).Contains(draftId))throw new InvalidOperationException("Reading/incoming publication lost pending draft.");
            ObserveDraftReceipt("CBRETURN|DRAFT_APPLIED|"+new string('f',32));if(pendingDraft==null)throw new InvalidOperationException("Unrelated draft receipt consumed pending draft.");
            CaptureImage(Path.Combine(directory,stem+"-draft-waiting.png"));BackgroundFixture(draftFile);File.AppendAllText(log,"CBRETURN|DRAFT_APPLIED|"+draftId+"\n");Tick().GetAwaiter().GetResult();if(pendingDraft!=null||File.ReadAllText(draftFile).Contains("draftGbk")||!draftState.Text.Contains("游戏已确认")||!draftTranslate.Enabled)throw new InvalidOperationException("Game receipt did not finalize draft exactly once.");
            CaptureImage(Path.Combine(directory,stem+"-draft.png"));
            QueueDraft("Привет!");ObserveDraftReceipt("CBRETURN|DRAFT_FAILED|"+pendingDraft.Id);if(pendingDraft!=null||!draftState.Text.Contains("未能填入"))throw new InvalidOperationException("Native failure falsely acknowledged.");
            QueueDraft("Привет!");pendingDraftExpiresUtc=DateTime.UtcNow.AddSeconds(-1);Tick().GetAwaiter().GetResult();if(pendingDraft!=null||File.ReadAllText(draftFile).Contains("draftGbk")||!draftState.Text.Contains("90 秒"))throw new InvalidOperationException("Expired draft remained queued.");
            QueueDraft("Привет!");draftCancel.PerformClick();if(pendingDraft!=null||File.ReadAllText(draftFile).Contains("draftGbk"))throw new InvalidOperationException("Cancelled draft remained queued.");
            QueueDraft("Привет!");string cleanupFile=draftFile+".cleanup-fixture";File.Move(draftFile,cleanupFile);Directory.CreateDirectory(draftFile);
            try {draftCancel.PerformClick();if(pendingDraft!=null||draftCleanupRoot!=temporary||draftTranslate.Enabled||!draftState.Text.Contains("正在重试"))throw new InvalidOperationException("Failed draft cleanup was forgotten or falsely confirmed.");}
            finally {Directory.Delete(draftFile);File.Move(cleanupFile,draftFile);}
            Tick().GetAwaiter().GetResult();if(draftCleanupRoot!=null||File.ReadAllText(draftFile).Contains("draftGbk")||!draftTranslate.Enabled)throw new InvalidOperationException("Draft cleanup did not retry after write recovery.");
            bool unsupportedRejected=false;try {new GameDraft("Привет 😀");}catch(IOException) {unsupportedRejected=true;}if(!unsupportedRejected)throw new InvalidOperationException("Lossy draft encoding was accepted.");
            QueueDraft("Привет!");capture.Checked=false;if(pendingDraft!=null||File.ReadAllText(draftFile).Contains("draftGbk"))throw new InvalidOperationException("Pause retained pending draft.");capture.Checked=true;
            ComposeFixture(log,temporary,draftFile,directory,stem);
            tabs.SelectedIndex=2;ReflowReading();Application.DoEvents();CaptureImage(Path.Combine(directory,stem+"-reading.png"));CaptureImage(Path.Combine(directory,stem+"-content.png"),true);
            long sameChoiceRevision=settingsRevision;fonts[0].PerformClick();if(settingsRevision<=sameChoiceRevision)throw new InvalidOperationException("Same reading preset cannot resync game font.");
            if(CanPublishAutomatic(captureEpoch,-10003)||CanPublishAutomatic(captureEpoch,-10004)||!CanPublishAutomatic(captureEpoch,-2)||!CanPublishAutomatic(captureEpoch,98765))throw new InvalidOperationException("Player chat scope leaked NPC or blocked a dynamic player channel.");
            var oldPreferences=new JavaScriptSerializer().Deserialize<UiPreferences>("{\"NpcOnly\":true,\"ReadingFontSize\":22,\"Provider\":\"google\"}");if(oldPreferences.ReadingFontSize!=22||oldPreferences.Provider!="google")throw new InvalidOperationException("Legacy NPC preference prevented migration of other choices.");
            tabs.SelectedIndex=3;ReflowReading();Application.DoEvents();CaptureImage(Path.Combine(directory,stem+"-help.png"));CaptureImage(Path.Combine(directory,stem+"-help-api.png"),true);
            float appFont=Font.Size;Size appSize=Size;long beforeSettings=settingsRevision;fontSize.Value=26;refreshSeconds.Value=5;tabs.SelectedIndex=2;ReflowReading();Application.DoEvents();CaptureImage(Path.Combine(directory,stem+"-large.png"));
            string readingData=File.ReadAllText(Path.Combine(Bridge.Addon(temporary),"Initial.lua"));if(Font.Size!=appFont||Size!=appSize||settingsRevision<=beforeSettings||!readingData.Contains("fontSize=26")||!readingData.Contains("refreshSeconds=5"))throw new InvalidOperationException("Reading settings changed EXE or did not reach game.");
            tabs.SelectedIndex=0;Application.DoEvents();int oldEpoch=captureEpoch;activeRequest=new System.Threading.CancellationTokenSource();SetBusy(true);if(!start.Enabled)throw new InvalidOperationException("Pause inaccessible during request.");start.PerformClick();if(capture.Checked||!File.ReadAllText(Path.Combine(Bridge.Addon(temporary),"Initial.lua")).Contains("capture=false,auto=true"))throw new InvalidOperationException("Pause lost reconnect polling.");if(!activeRequest.IsCancellationRequested)throw new InvalidOperationException("Pause did not cancel remaining translation segments.");activeRequest.Dispose();activeRequest=null;
            ProcessFailure(new Row {automatic=true,channel=-2},oldEpoch,temporary,new Exception("STALE FAILURE FIXTURE"));if(lastFailure!=null)throw new InvalidOperationException("Stale failure replaced pause status.");capture.Checked=true;if(CanPublishAutomatic(oldEpoch,-2))throw new InvalidOperationException("Pre-pause request may publish.");
            File.AppendAllText(log,"CBRETURN|HEARTBEAT|"+loadedRevision+"|1\n");Tick().GetAwaiter().GetResult();if(gameReady)throw new InvalidOperationException("Previous epoch restored readiness.");
            ProcessFailure(new Row {automatic=true,channel=-2},captureEpoch,temporary,new DeepSeekException(401,"FIXTURE KEY ERROR"));SetBusy(false);if(capture.Checked||!key.Enabled||lastFailure!="FIXTURE KEY ERROR")throw new InvalidOperationException("Credential failure did not pause and unlock key.");
            capture.Checked=true;ProcessFailure(new Row {automatic=true,channel=-2},captureEpoch,temporary,new DeepSeekException(429,"FIXTURE RATE LIMIT"));if((next-DateTime.UtcNow).TotalSeconds<25)throw new InvalidOperationException("Rate limit not backed off.");buffer.ClearQueue();capture.Checked=false;SetBusy(false);
            foreach(string provider in TranslationServices.ProviderIds) {SelectProvider(provider);Application.DoEvents();tabs.SelectedIndex=0;CaptureImage(Path.Combine(directory,stem+"-"+provider+".png"));}SelectProvider(TranslationServices.DefaultProvider);
            Size fullSize=Size;Size=new Size(940,710);ReflowReading();Application.DoEvents();CaptureImage(Path.Combine(directory,stem+"-compact.png"));if(!homeStacked)throw new InvalidOperationException("Narrow home did not stack its columns.");Size=fullSize;ReflowReading();Application.DoEvents();
            using(var dialog=new CloseChoiceDialog(true)) {dialog.Show(this);Application.DoEvents();using(var bitmap=new Bitmap(dialog.Width,dialog.Height)) {dialog.DrawToBitmap(bitmap,new Rectangle(Point.Empty,bitmap.Size));bitmap.Save(Path.Combine(directory,stem+"-close.png"),System.Drawing.Imaging.ImageFormat.Png);}dialog.Close();}
            using(var reopened=new App(null,false,true)) {reopened.SetCandidates(new[]{temporary});if(!reopened.uninstall.Enabled||reopened.currentRoot!=null||reopened.capture.Checked)throw new InvalidOperationException("Uninstall requires key or translation startup.");}
            string alternate=Path.Combine(temporary,"second-game");Directory.CreateDirectory(Path.Combine(alternate,"bin"));Directory.CreateDirectory(Path.Combine(alternate,"data"));File.WriteAllText(Path.Combine(alternate,"bin","AOgame.exe"),"INERT UI FIXTURE");
            SetCandidates(new[]{alternate});if(InstalledRoot!=null||uninstall.Enabled)throw new InvalidOperationException("Uninstall points at previously selected game.");
            Bridge.Install(alternate);SetBusy(false);if(InstalledRoot!=alternate||!uninstall.Enabled)throw new InvalidOperationException("Uninstall did not follow selected installed game.");
            SetCandidates(new[]{temporary});if(InstalledRoot!=temporary||!uninstall.Enabled)throw new InvalidOperationException("Uninstall did not return to first game.");
            capture.Checked=true;QueueDraft("Final exit fixture","en");using(var exiting=new System.Threading.CancellationTokenSource()) {activeRequest=exiting;lifetime.ClosePrompt=delegate {return CloseDecision.Exit;};Close();if(!exiting.IsCancellationRequested||!closing||!lifetime.ShutdownCompleted||pendingDraft!=null||!File.ReadAllText(draftFile).Contains("capture=false")||File.ReadAllText(draftFile).Contains("draftGbk"))throw new InvalidOperationException("Confirmed exit did not cancel and disable translation.");activeRequest=null;}
            Console.WriteLine("PASS: read-only conversation status, background/cancel preserve timer/request/draft and local translation, tray restoration, confirmed exit cleanup, compact home, CP936 draft receipts and game compose; free/DeepSeek UI, game font, ordered history, atomic retry, epochs/heartbeat/reconnect and uninstall selection; no live services or real game");
        }finally {if(!IsDisposed)Close();if(Path.GetFullPath(temporary).StartsWith(Path.GetFullPath(Path.GetTempPath()),StringComparison.OrdinalIgnoreCase)&&Path.GetFileName(temporary).StartsWith("lb-modern-ui-",StringComparison.Ordinal)&&Directory.Exists(temporary))Directory.Delete(temporary,true);}
    }
    void CaptureImage(string file,bool atBottom=false) {tabs.SelectedTab.AutoScrollPosition=atBottom?new Point(0,tabs.SelectedTab.VerticalScroll.Maximum):Point.Empty;Application.DoEvents();Directory.CreateDirectory(Path.GetDirectoryName(Path.GetFullPath(file)));using(var bitmap=new Bitmap(Width,Height)) {DrawToBitmap(bitmap,new Rectangle(Point.Empty,bitmap.Size));bitmap.Save(file,System.Drawing.Imaging.ImageFormat.Png);}}
}
}
