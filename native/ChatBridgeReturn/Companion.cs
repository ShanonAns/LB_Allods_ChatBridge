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
public sealed class RecoveryBackoff {public int retriesStarted;public long nextRetryUtcTicks;}
public sealed class UiPreferences {public float FontSize=12;public int ReadingFontSize=22,RefreshSeconds=3;public long SettingsRevision,ChannelRevision,HighlightRevision;public string Provider=TranslationServices.DefaultProvider,GameLanguage="ru",HighlightKeywords="",HighlightColor="gold";public bool HighlightEnabled,ShowTimestamp;public bool ShowChannel=true,ShowNickname=true;public int QueueLimit=200,HistoryLimit=80;public bool NotifySocial,NotifyProgress,NotifyPartyLoot,SoundWhisper,SoundKeywords;public string GameRoot;public Dictionary<string,RecoveryBackoff> RecoveryRetries;}
public sealed partial class App : Form {
    const long MaximumChannelRevision=9999999999999L;
    const int MaximumRecoveryHistory=320,MaximumAutomaticRecoveryCycles=2;
    readonly TextBox key=new TextBox(),status=new TextBox(),draftInput=new TextBox(),draftPreview=new TextBox();
    readonly ComboBox providerChoice=new ComboBox(),draftLanguage=new ComboBox();readonly Label providerHint=new Label(),privacyNotice=new Label();readonly TableLayoutPanel keyArea=new TableLayoutPanel();
    readonly SoftButton choose=new SoftButton(),start=new SoftButton {Primary=true},scan=new SoftButton(),uninstall=new SoftButton(),serviceTest=new SoftButton(),draftTranslate=new SoftButton {Primary=true},draftCancel=new SoftButton();
    readonly CheckBox rememberKey=new CheckBox();
    readonly TextBox personalGlossaryEditor=new TextBox(),highlightKeywordsEditor=new TextBox();
    readonly CheckBox highlightEnabled=new CheckBox();readonly ComboBox highlightColor=new ComboBox();readonly SoftButton saveLocalLanguage=new SoftButton();readonly Label localLanguageStatus=new Label();
    readonly SoftButton draftOnly=new SoftButton(),draftCopy=new SoftButton(),draftFill=new SoftButton();
    readonly CheckBox capture=new CheckBox(),auto=new CheckBox();
    readonly NumericUpDown fontSize=new NumericUpDown(),refreshSeconds=new NumericUpDown();
    readonly ContentTabs tabs=new ContentTabs();readonly ComboBox candidates=new ComboBox();
    readonly NavigationButton[] navigation=new NavigationButton[4];readonly SoftButton background=new SoftButton();
    AppLifetime lifetime;SoftCard runtimeDetails;SoftButton detailsToggle;TableLayoutPanel aboutHistory;LinkLabel projectLink;readonly Label aboutVersion=new Label();
    readonly Label homeState=new Label(),homeDetail=new Label(),finderHint=new Label(),keyState=new Label(),legacyHint=new Label(),homeServiceAlert=new Label(),draftState=new Label();readonly LinkLabel deepSeekLink=new LinkLabel();
    readonly Label homeService=new Label(),homeGame=new Label(),pageTitle=new Label(),pageHint=new Label();
    readonly TranslationStats numbers=new TranslationStats();
    readonly SoftCard hero=new SoftCard {Portrait=true,BackColor=Theme.AccentSoft};
    readonly TableLayoutPanel shell=new TableLayoutPanel();
    readonly ToolTip tips=new ToolTip {ShowAlways=true,AutoPopDelay=15000};
    readonly SoftButton serviceSettings=new SoftButton();
    readonly SoftCard settingsSummary=new SoftCard(),statsCard=new SoftCard();
    readonly List<Control> environmentRows=new List<Control>();
    readonly Icon appIcon=Branding.CreateIcon();
    readonly List<Row> rows=new List<Row>();readonly HashSet<string> activeRevisions=new HashSet<string>();readonly Queue<string> revisionOrder=new Queue<string>();
    readonly Dictionary<string,long> publicationTimes=new Dictionary<string,long>(StringComparer.Ordinal);
    long lastAcknowledgedPublicationMs=-1,deliveryTransitMs;bool publicationWriteFailed;Func<long> fixtureDeliveryClock;
    long lastPluginIssueMs=-1,feedRetries;
    string lastPluginIssue;
    long lastServiceFailureMs=-1;
    string lastServiceProvider,lastServiceFailure;
    int lastServiceHttpStatus;
    long DeliveryNowMs {get {return fixtureDeliveryClock==null?uptime.ElapsedMilliseconds:fixtureDeliveryClock();}}
    readonly ChatBuffer buffer=new ChatBuffer();readonly LogTail tail=new LogTail();readonly Timer timer=new Timer();
    readonly HashSet<string> retiredCaptureSessions=new HashSet<string>(StringComparer.Ordinal);readonly Queue<string> retiredCaptureSessionOrder=new Queue<string>();
    string activeCaptureSession,activeCaptureRoot;int activeCaptureEpoch=-1;
    readonly TranslationCache translationCache=new TranslationCache();readonly Dictionary<string,RecoveryBackoff> recoveryRetries=new Dictionary<string,RecoveryBackoff>(StringComparer.Ordinal);long cacheHits;
    readonly Stopwatch uptime=Stopwatch.StartNew();readonly SoftButton diagnosticExport=new SoftButton();readonly Label diagnosticSummary=new Label();
    Func<string> diagnosticsSavePath;
    readonly string preferencesFile,credentialsFile,personalGlossaryFile;readonly bool fixtureMode;string personalGlossaryLoadWarning,initialHighlightKeywords="",initialHighlightColor="gold";bool initialHighlightEnabled,initialShowTimestamp,initialShowChannel=true,initialShowNickname=true;
    System.Threading.CancellationTokenSource activeRequest;
    Func<string,string,System.Threading.CancellationToken,Task<string>> fixtureDraftTranslation;
    GameDraft pendingDraft;string pendingDraftRoot,draftCleanupRoot,draftCleanupMessage;DateTime pendingDraftExpiresUtc;bool drafting;
    ComposeRequest queuedCompose,activeCompose;ComposeStatus composeStatus;string composeStatusRoot,pendingDraftComposeId,previewLanguage="ru";bool composePublishPending;
    ServiceStatus serviceStatus;string serviceStatusRoot;bool servicePublishPending;
    sealed class PendingProviderSwitch {public string Root,Revision,Provider,RequestId;public int Epoch;}
    PendingProviderSwitch pendingGameProviderSwitch;
    readonly HashSet<string> providerRequestsSeen=new HashSet<string>(StringComparer.Ordinal);readonly Queue<string> providerRequestOrder=new Queue<string>();
    readonly HashSet<string> composeSeen=new HashSet<string>();readonly Queue<string> composeSeenOrder=new Queue<string>();
    bool busy,reading,initializing=true,closing,reflowing,discovering,gameReady,migratedLegacy;
    int captureEpoch;long settingsRevision,channelRevision,highlightRevision;string gameProviderAckRevision,gameProviderAckRequestId;int lastPublishedQueueDepth=-1;string lastPublishedQueueState;bool queueStatusPublishPending,lastPublishedAssistantConnected;DateTime activeAutomaticStartedUtc=DateTime.MinValue;DateTime nextQueueAgePublishUtc=DateTime.MinValue,nextRecoveryScanUtc=DateTime.MinValue;DateTime next=DateTime.MinValue,lastWarning=DateTime.MinValue,lastGameSeenUtc=DateTime.MinValue;Row activeAutomaticRow;bool channelStatePublishPending;
    string currentRoot,rememberedRoot,publishedRevision,confirmedRevision,lastFailure;
    long gameClockSampleMs;DateTime gameClockSampleReceivedUtc=DateTime.MinValue;string gameClockSampleRoot,gameClockSampleRevision;int gameClockSampleEpoch=-1;
    public App(string initialRoot=null,bool startCapture=false,bool fixture=false):this(initialRoot,startCapture,fixture,null) {}
    internal App(string initialRoot,bool startCapture,bool fixture,string preferencesOverride) {
        fixtureMode=fixture;
        string local=Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),"LB_Allods_ChatBridge");
        preferencesFile=fixture?preferencesOverride:Path.Combine(local,"preferences.json");credentialsFile=fixture?null:Path.Combine(local,"deepseek.key");personalGlossaryFile=fixture?null:Path.Combine(local,"personal-glossary.json");
        UiPreferences preferences=ReadPreferences();LoadRecoveryRetries(preferences.RecoveryRetries);InitializeReaderTools(preferences,local);rememberedRoot=preferences.GameRoot;buffer.Capacity=200;settingsRevision=Math.Max(0,preferences.SettingsRevision);channelRevision=preferences.ChannelRevision>0&&preferences.ChannelRevision<MaximumChannelRevision?preferences.ChannelRevision:0;highlightRevision=preferences.HighlightRevision>0&&preferences.HighlightRevision<MaximumChannelRevision?preferences.HighlightRevision:0;initialHighlightEnabled=preferences.HighlightEnabled;initialShowTimestamp=preferences.ShowTimestamp;initialShowChannel=preferences.ShowChannel;initialShowNickname=preferences.ShowNickname;initialHighlightColor=ValidHighlightColor(preferences.HighlightColor)?preferences.HighlightColor:"gold";try {initialHighlightKeywords=String.Join(Environment.NewLine,GameGlossary.ParseHighlightKeywords(preferences.HighlightKeywords??"").ToArray());}catch(ArgumentException ex) {initialHighlightKeywords="";personalGlossaryLoadWarning="已忽略无效的重点词偏好："+ex.Message;}GameGlossary.SetPersonalTerms(ReadPersonalGlossary());
        Text="巫师之怒聊天翻译助手  ·  ChatBridge";Icon=appIcon;AutoScaleDimensions=new SizeF(96f,96f);AutoScaleMode=AutoScaleMode.Dpi;
        float initialFont=10.5f;
        Font=new Font("Microsoft YaHei UI",initialFont);BackColor=Theme.Canvas;ForeColor=Theme.Ink;
        Rectangle work=Screen.PrimaryScreen.WorkingArea;ClientSize=new Size(Math.Min(980,Math.Max(720,work.Width-40)),Math.Min(714,Math.Max(560,work.Height-64)));
        MinimumSize=new Size(Math.Min(720,work.Width),Math.Min(560,work.Height));StartPosition=FormStartPosition.CenterScreen;
        BuildShell();
        key.UseSystemPasswordChar=true;key.AccessibleName="DeepSeek 密钥";key.Text=DeepSeekSettings.ReadKey(credentialsFile);rememberKey.Text="在这台电脑加密记住";rememberKey.Checked=true;rememberKey.AutoSize=true;
        auto.Checked=true;fontSize.Minimum=14;fontSize.Maximum=30;fontSize.Increment=2;fontSize.Value=Bridge.NormalizeGameFontSize(preferences.ReadingFontSize);
        refreshSeconds.Minimum=2;refreshSeconds.Maximum=60;refreshSeconds.Value=Math.Max(2,Math.Min(60,preferences.RefreshSeconds));
        providerChoice.DropDownStyle=ComboBoxStyle.DropDownList;providerChoice.AccessibleName="翻译服务";foreach(string provider in TranslationServices.ProviderIds)providerChoice.Items.Add(TranslationServices.ChoiceLabel(provider));SelectProvider(preferences.Provider);
        draftLanguage.DropDownStyle=ComboBoxStyle.DropDownList;draftLanguage.Items.AddRange(new object[]{"俄语 · Русский","英语 · English"});draftLanguage.SelectedIndex=preferences.GameLanguage=="en"?1:0;draftLanguage.AccessibleName="发言目标语言";
        draftInput.ReadOnly=true;BuildHome(tabs.TabPages[0]);BuildSettings(tabs.TabPages[1]);BuildReaderSettings(tabs.TabPages[1]);BuildHelp(tabs.TabPages[2]);BuildAbout(tabs.TabPages[3]);
        choose.Click+=delegate {SelectRoot();};scan.Click+=async delegate {await Discover();};
        start.Click+=delegate {if(capture.Checked)capture.Checked=false;else {if(SelectedRoot==null)SelectRoot();if(SelectedRoot!=null)StartSelected();}};
        candidates.SelectedIndexChanged+=delegate {SetBusy(busy);};
        capture.CheckedChanged+=delegate {captureEpoch++;ClearGameClockSample();if(!capture.Checked) {CancelRequest();CancelCompose("已暂停中文发言，请重新点击翻译。");DiscardDraft("已暂停，取消等待填入；游戏内已有内容请自行检查。",false);}OptionsChanged();};
        fontSize.ValueChanged+=delegate {ApplyReadingChoice();};
        refreshSeconds.ValueChanged+=delegate {SavePreferences();PublishReading();};
        providerChoice.SelectedIndexChanged+=delegate {lastFailure=null;ClearServiceStatus(true);next=TranslationServices.NextAvailableAt(Provider);UpdateProvider();if(capture.Checked&&!busy)RecoverPersistedRows(true,true);SavePreferences();};
        key.TextChanged+=delegate {translationCache.Clear();lastFailure=null;ClearServiceStatus(true);UpdateKeyState();if(capture.Checked&&!busy)RecoverPersistedRows(true,true);SavePreferences();};rememberKey.CheckedChanged+=delegate {if(!initializing&&!rememberKey.Checked)try {DeepSeekSettings.StoreKey(credentialsFile,"",false);}catch(Exception ex) {Say(ex.Message);}};
        serviceTest.Click+=async delegate {await TestService();};uninstall.Click+=delegate {Remove();};draftTranslate.Click+=async delegate {await DraftToGame();};draftOnly.Click+=async delegate {await DraftToGame(false);};draftLanguage.SelectedIndexChanged+=delegate {SavePreferences();};saveLocalLanguage.Click+=delegate {SaveLocalLanguageSettings();};
        draftCancel.Click+=delegate {if(drafting)CancelRequest();CancelCompose("已取消中文发言；游戏内已有内容请自行检查。");DiscardDraft("已取消等待；游戏内已有内容请自行检查。",true);PublishCompose();};
        draftCopy.Click+=delegate {try {Clipboard.SetText(CopyableDraft());draftState.Text="已复制译文，可以粘贴到游戏聊天栏。";}catch(Exception ex) {draftState.Text="复制失败，请选中译文后按 Ctrl+C。";Say(ex.Message);}};
        draftFill.Click+=delegate {try {if(!gameReady)throw new IOException("请等待游戏连接后再填入，或先复制译文。");QueueDraft(CopyableDraft(),previewLanguage);}catch(Exception ex) {draftState.Text=ex.Message;}};
        timer.Interval=1000;timer.Tick+=async delegate {try {await Tick();}catch(Exception) {reading=false;if(closing||IsDisposed)return;lastFailure=BackgroundWarning;if((DateTime.UtcNow-lastWarning).TotalSeconds>10) {Say(lastFailure);lastWarning=DateTime.UtcNow;}UpdateDiagnostics();}};
        lifetime=new AppLifetime(this,appIcon,delegate {return capture.Checked;},Shutdown,fixture);
        background.Click+=delegate {lifetime.MinimizeToTray();};
        SizeChanged+=delegate {ReflowReading();};tabs.SizeChanged+=delegate {ReflowReading();};
        initializing=false;UpdateProvider();UpdateKeyState();SetBusy(false);UpdateDiagnostics();
        Say("三种免费翻译可选，无需密钥；也可选择 DeepSeek。只有点击开始才处理新消息，中文保留原文。");
        Shown+=async delegate {Rectangle available=Screen.FromControl(this).WorkingArea;Size=new Size(Math.Min(Width,available.Width),Math.Min(Height,available.Height));ReflowReading();tabs.TabPages[0].AutoScrollPosition=Point.Empty;if(fixture)return;if(initialRoot!=null) {string root=GameDiscovery.NormalizeCandidate(initialRoot);if(root!=null) {SetCandidates(new[]{root});if(startCapture)StartSelected();}}else await Discover();};
        if(!fixture)timer.Start();
    }
    bool exitPublicationPending,exitRetriesFinished;int exitRetryCount;Timer exitRetryTimer;
    bool TryExitPublication() {
        if(currentRoot==null)return true;
        try {PublishRows(currentRoot,rows,false);return true;}
        catch(IOException){return false;}catch(UnauthorizedAccessException){return false;}
    }
    protected override void Dispose(bool disposing) {if(disposing) {translationCache.Clear();if(lifetime!=null)lifetime.Dispose();tips.Dispose();timer.Dispose();if(exitRetryTimer!=null)exitRetryTimer.Dispose();}base.Dispose(disposing);if(disposing)appIcon.Dispose();}
    void Shutdown() {if(closing)return;ResetGameProviderSwitch();MarkPendingReaderRows("paused");ClearGameClockSample();CancelCompose("助手已退出，请重新打开并开始翻译。");closing=true;translationCache.Clear();timer.Stop();CancelRequest();pendingDraft=null;pendingDraftRoot=null;pendingDraftComposeId=null;exitPublicationPending=!TryExitPublication();key.Clear();}
    protected override void OnFormClosing(FormClosingEventArgs e) {
        base.OnFormClosing(e); // AppLifetime obtains the user's choice before invoking Shutdown.
        if(e.Cancel||!closing||!exitPublicationPending||exitRetriesFinished)return;
        if(e.CloseReason==CloseReason.WindowsShutDown||e.CloseReason==CloseReason.TaskManagerClosing)return;
        e.Cancel=true;if(exitRetryTimer!=null)return;
        homeState.Text="正在退出 · 等待游戏文件释放";homeDetail.Text="正在重试清除待填草稿和暂停状态。";Enabled=false;
        exitRetryTimer=new Timer {Interval=200};exitRetryTimer.Tick+=delegate {RetryExitPublication();};exitRetryTimer.Start();
    }
    void RetryExitPublication() {
        exitRetryCount++;exitPublicationPending=!TryExitPublication();if(exitPublicationPending&&exitRetryCount<3)return;
        exitRetriesFinished=true;if(exitRetryTimer!=null){exitRetryTimer.Stop();exitRetryTimer.Dispose();exitRetryTimer=null;}Enabled=true;
        if(exitPublicationPending&&!fixtureMode)MessageBox.Show(this,"助手已停止，但游戏文件暂时无法更新。若有待填入的草稿，请在游戏中取消或等待其过期，再检查输入栏。","退出前同步未完成",MessageBoxButtons.OK,MessageBoxIcon.Warning);
        Close();
    }
    void BuildShell() {
        shell.Dock=DockStyle.Fill;shell.ColumnCount=2;shell.RowCount=2;shell.Margin=Padding.Empty;shell.BackColor=Theme.Canvas;
        shell.ColumnStyles.Add(new ColumnStyle(SizeType.Absolute,188));shell.ColumnStyles.Add(new ColumnStyle(SizeType.Percent,100));
        shell.RowStyles.Add(new RowStyle(SizeType.Absolute,92));shell.RowStyles.Add(new RowStyle(SizeType.Percent,100));Controls.Add(shell);
        var sidebar=new TableLayoutPanel {Dock=DockStyle.Fill,ColumnCount=1,RowCount=6,Margin=Padding.Empty,Padding=new Padding(12,0,12,0),BackColor=Theme.Navy};
        shell.Controls.Add(sidebar,0,0);shell.SetRowSpan(sidebar,2);sidebar.ColumnStyles.Add(new ColumnStyle(SizeType.Percent,100));
        sidebar.RowStyles.Add(new RowStyle(SizeType.Absolute,108));sidebar.Controls.Add(new BrandBanner(),0,0);
        string[] titles={"运行状态","服务设置","使用帮助","关于项目"};
        string[] hints={"在游戏里阅读和发言，助手可在后台运行。","更换游戏位置或翻译服务前，请先暂停翻译。","首次安装、日常使用与故障排查","查看项目信息和版本记录"};
        Glyph[] icons={Glyph.Overview,Glyph.Sliders,Glyph.Book,Glyph.Info};
        for(int i=0;i<titles.Length;i++) {
            int index=i;var nav=new NavigationButton {Text=titles[i],Symbol=icons[i],AccessibleDescription=hints[i],Dock=DockStyle.Fill,Selected=i==0,TabIndex=i};
            navigation[i]=nav;sidebar.RowStyles.Add(new RowStyle(SizeType.Absolute,54));
            nav.Click+=delegate {tabs.SelectedIndex=index;};sidebar.Controls.Add(nav,0,i+1);
            tabs.TabPages.Add(new TabPage(titles[i]) {AutoScroll=true,BackColor=Theme.Canvas,Padding=Padding.Empty});
        }
        sidebar.RowStyles.Add(new RowStyle(SizeType.Percent,100));sidebar.Controls.Add(new StarMap(),0,5);
        var header=new TableLayoutPanel {Dock=DockStyle.Fill,ColumnCount=2,RowCount=2,Margin=Padding.Empty,Padding=new Padding(0,6,0,0)};
        header.ColumnStyles.Add(new ColumnStyle(SizeType.Percent,100));header.ColumnStyles.Add(new ColumnStyle(SizeType.AutoSize));
        header.RowStyles.Add(new RowStyle(SizeType.Percent,55));header.RowStyles.Add(new RowStyle(SizeType.Percent,45));
        shell.Controls.Add(header,1,0);
        pageTitle.Text=titles[0];pageTitle.Font=new Font(Font.FontFamily,17,FontStyle.Bold);pageTitle.Dock=DockStyle.Fill;pageTitle.TextAlign=ContentAlignment.BottomLeft;pageTitle.Margin=Padding.Empty;
        pageHint.Text=hints[0];pageHint.Font=new Font(Font.FontFamily,9.5f);pageHint.ForeColor=Theme.Muted;pageHint.Dock=DockStyle.Fill;pageHint.AutoEllipsis=true;pageHint.Margin=new Padding(1,3,4,0);
        header.Controls.Add(pageTitle,0,0);header.Controls.Add(pageHint,0,1);
        background.Text="最小化到托盘";background.Symbol=Glyph.Tray;background.AutoSize=false;background.Size=new Size(144,38);background.Anchor=AnchorStyles.Right;
        background.Font=new Font(Font.FontFamily,9.75f);background.AccessibleName="最小化到托盘并保持运行";background.Margin=Padding.Empty;
        tips.SetToolTip(background,"保持当前运行状态，双击托盘图标恢复窗口");header.Controls.Add(background,1,0);header.SetRowSpan(background,2);
        tabs.Dock=DockStyle.Fill;shell.Controls.Add(tabs,1,1);
        tabs.SelectedIndexChanged+=delegate {
            int current=tabs.SelectedIndex;if(current<0)return;
            pageTitle.Text=titles[current];pageHint.Text=hints[current];
            for(int i=0;i<navigation.Length;i++) {navigation[i].Selected=current==i;navigation[i].Invalidate();}
            ReflowReading();
        };
    }
    static TableLayoutPanel Table(int columns=1) {var table=new TableLayoutPanel {ColumnCount=columns,AutoSize=true,AutoSizeMode=AutoSizeMode.GrowAndShrink,Dock=DockStyle.Top,GrowStyle=TableLayoutPanelGrowStyle.AddRows,Margin=Padding.Empty,Padding=Padding.Empty};if(columns==1)table.ColumnStyles.Add(new ColumnStyle(SizeType.Percent,100));return table;}
    static Label Label(string text) {return new Label {Text=text,AutoSize=true,UseMnemonic=false,Margin=new Padding(0,4,0,8),ForeColor=Theme.Ink};}
    static Label Muted(string text) {var label=Label(text);label.ForeColor=Theme.Muted;return label;}
    Label Heading(string text) {var label=Label(text);label.Font=new Font(Font.FontFamily,12,FontStyle.Bold);label.Margin=new Padding(0,0,0,11);return label;}
    TableLayoutPanel Card(Control parent,string heading) {var card=new SoftCard();var table=Table();card.Controls.Add(table);parent.Controls.Add(card);if(heading!=null)table.Controls.Add(Heading(heading));return table;}
    TableLayoutPanel Page(TabPage page) {var body=Table();body.Padding=new Padding(1,0,1,0);page.Controls.Add(body);return body;}
    void BuildHome(TabPage page) {
        var body=Page(page);
        body.Controls.Add(hero);var run=Table();run.BackColor=hero.BackColor;hero.Controls.Add(run);
        homeState.AutoSize=true;homeState.Font=new Font(Font.FontFamily,18,FontStyle.Bold);homeState.ForeColor=Theme.Accent;homeState.Margin=new Padding(0,0,0,8);run.Controls.Add(homeState);
        homeDetail.AutoSize=true;homeDetail.UseMnemonic=false;homeDetail.ForeColor=Color.FromArgb(79,69,110);homeDetail.Font=new Font(Font.FontFamily,10.5f);homeDetail.Margin=new Padding(0,0,0,20);run.Controls.Add(homeDetail);
        start.Text="开始翻译";start.Symbol=Glyph.Play;start.AutoSize=false;start.Size=new Size(188,45);start.Font=new Font(Font.FontFamily,11,FontStyle.Bold);start.Margin=Padding.Empty;run.Controls.Add(start);
        homeServiceAlert.AutoSize=true;homeServiceAlert.UseMnemonic=false;homeServiceAlert.Dock=DockStyle.Top;homeServiceAlert.Font=new Font(Font.FontFamily,10,FontStyle.Bold);
        homeServiceAlert.Padding=new Padding(14,10,14,10);homeServiceAlert.Margin=new Padding(1,0,1,14);homeServiceAlert.Visible=false;body.Controls.Add(homeServiceAlert);
        body.Controls.Add(statsCard);statsCard.Controls.Add(numbers);
        var summary=Table();settingsSummary.Controls.Add(summary);body.Controls.Add(settingsSummary);
        var title=Table(2);title.ColumnStyles.Add(new ColumnStyle(SizeType.Percent,100));title.ColumnStyles.Add(new ColumnStyle(SizeType.AutoSize));
        var heading=Heading("当前配置");heading.Anchor=AnchorStyles.Left;heading.Margin=Padding.Empty;title.Controls.Add(heading,0,0);
        serviceSettings.Text="管理设置";serviceSettings.AutoSize=false;serviceSettings.Size=new Size(116,34);serviceSettings.Quiet=true;serviceSettings.Symbol=Glyph.Sliders;
        serviceSettings.AccessibleName="打开翻译服务和游戏设置";serviceSettings.Margin=Padding.Empty;serviceSettings.Click+=delegate {ShowServiceSettings();};
        title.Controls.Add(serviceSettings,1,0);summary.Controls.Add(title);
        AddSummaryRow(summary,Glyph.Service,"翻译服务",homeService);
        summary.Controls.Add(new Panel {Dock=DockStyle.Top,Height=1,Margin=new Padding(0,1,0,1),BackColor=Theme.Line});
        AddSummaryRow(summary,Glyph.Folder,"游戏位置",homeGame);
        legacyHint.AutoSize=true;legacyHint.ForeColor=Theme.Warning;legacyHint.Margin=new Padding(0,8,0,0);summary.Controls.Add(legacyHint);

    }
    void AddSummaryRow(Control parent,Glyph symbol,string caption,Label value) {
        var row=Table(3);row.Margin=new Padding(0,11,0,11);row.ColumnStyles.Add(new ColumnStyle(SizeType.AutoSize));
        row.ColumnStyles.Add(new ColumnStyle(SizeType.Absolute,110));row.ColumnStyles.Add(new ColumnStyle(SizeType.Percent,100));
        row.Controls.Add(new RowIcon {Symbol=symbol,AccessibleName=caption},0,0);
        var name=Muted(caption);name.Anchor=AnchorStyles.Left;name.Margin=new Padding(12,0,0,0);row.Controls.Add(name,1,0);
        value.Dock=DockStyle.Fill;value.Margin=Padding.Empty;value.AutoEllipsis=true;value.UseMnemonic=false;value.TextAlign=ContentAlignment.MiddleLeft;
        value.AccessibleName=caption;value.Font=new Font(Font.FontFamily,10.5f,symbol==Glyph.Service?FontStyle.Bold:FontStyle.Regular);
        row.Controls.Add(value,2,0);parent.Controls.Add(row);environmentRows.Add(row);
    }
    void BuildSettings(TabPage page) {
        var body=Page(page);var location=Card(body,"游戏位置");
        candidates.DropDownStyle=ComboBoxStyle.DropDownList;candidates.Dock=DockStyle.Top;candidates.AccessibleName="游戏安装位置";candidates.Margin=new Padding(0,0,0,12);location.Controls.Add(candidates);
        var finder=new FlowLayoutPanel {AutoSize=true,Dock=DockStyle.Top,WrapContents=true,Margin=Padding.Empty};
        choose.Text="选择游戏";choose.Symbol=Glyph.Folder;scan.Text="重新查找";scan.Symbol=Glyph.Search;
        foreach(var action in new[]{choose,scan}) {action.AutoSize=false;action.Size=new Size(128,39);finder.Controls.Add(action);}
        location.Controls.Add(finder);
        finderHint.AutoSize=true;finderHint.ForeColor=Theme.Muted;finderHint.Font=new Font(Font.FontFamily,9.75f);finderHint.Margin=new Padding(0,3,0,0);location.Controls.Add(finderHint);
        var setup=Card(body,"翻译服务");providerChoice.Dock=DockStyle.Top;providerChoice.Margin=new Padding(0,0,0,9);setup.Controls.Add(providerChoice);
        providerHint.AutoSize=true;providerHint.ForeColor=Theme.Muted;providerHint.Font=new Font(Font.FontFamily,10);providerHint.Margin=new Padding(0,0,0,10);setup.Controls.Add(providerHint);
        keyArea.AutoSize=true;keyArea.AutoSizeMode=AutoSizeMode.GrowAndShrink;keyArea.Dock=DockStyle.Top;keyArea.ColumnCount=1;keyArea.ColumnStyles.Add(new ColumnStyle(SizeType.Percent,100));keyArea.GrowStyle=TableLayoutPanelGrowStyle.AddRows;keyArea.Margin=Padding.Empty;
        keyArea.Controls.Add(Muted("DeepSeek 密钥 · 只需填写一次"));key.Dock=DockStyle.Top;key.Margin=new Padding(0,0,0,8);keyArea.Controls.Add(key);
        keyArea.Controls.Add(rememberKey);keyState.AutoSize=true;keyState.Font=new Font(Font.FontFamily,10);keyState.Margin=new Padding(0,4,0,4);keyArea.Controls.Add(keyState);
        deepSeekLink.Text="打开 DeepSeek 平台 · 创建或查看 API Key  ↗";deepSeekLink.AutoSize=true;deepSeekLink.LinkColor=Theme.Accent;deepSeekLink.ActiveLinkColor=Color.FromArgb(42,64,170);deepSeekLink.Margin=new Padding(0,2,0,10);deepSeekLink.AccessibleName="打开 DeepSeek API Key 管理页面";deepSeekLink.Links.Add(0,deepSeekLink.Text.Length);deepSeekLink.LinkClicked+=delegate {OpenDeepSeekApi();};keyArea.Controls.Add(deepSeekLink);setup.Controls.Add(keyArea);
        privacyNotice.AutoSize=true;privacyNotice.ForeColor=Theme.Muted;privacyNotice.Font=new Font(Font.FontFamily,10);privacyNotice.Dock=DockStyle.Top;privacyNotice.BackColor=Theme.Canvas;privacyNotice.Padding=new Padding(11,9,11,9);privacyNotice.Margin=Padding.Empty;setup.Controls.Add(privacyNotice);
        var advanced=Expandable(body,"高级连接选项");var intervalRow=new FlowLayoutPanel {AutoSize=true,Dock=DockStyle.Top,WrapContents=true};intervalRow.Controls.Add(Label("游戏每隔"));refreshSeconds.Width=72;refreshSeconds.Margin=new Padding(6,2,8,0);refreshSeconds.AccessibleName="游戏刷新间隔秒数";intervalRow.Controls.Add(refreshSeconds);intervalRow.Controls.Add(Label("秒检查已有译文"));advanced.Controls.Add(intervalRow);advanced.Controls.Add(Muted("默认 3 秒。这只控制已有译文的检查，在线翻译和排队耗时另计。字号、配色与面板大小请在游戏内调整。"));
        var language=Expandable(body,"个人术语表与重点词");
        language.Controls.Add(Muted("术语只保存在这台电脑；完整消息精确命中时优先于内置词库。每行一条，格式：俄文或缩写=中文。"));
        personalGlossaryEditor.Multiline=true;personalGlossaryEditor.AcceptsReturn=true;personalGlossaryEditor.ScrollBars=ScrollBars.Vertical;personalGlossaryEditor.WordWrap=false;personalGlossaryEditor.Height=128;personalGlossaryEditor.Dock=DockStyle.Top;personalGlossaryEditor.MaxLength=90000;personalGlossaryEditor.AccessibleName="个人术语表，每行原文等于译文";personalGlossaryEditor.Text=GameGlossary.FormatPersonalTerms(GameGlossary.GetPersonalTerms());personalGlossaryEditor.Margin=new Padding(0,2,0,10);language.Controls.Add(personalGlossaryEditor);
        highlightEnabled.Text="启用游戏内重点词高亮";highlightEnabled.AutoSize=true;highlightEnabled.Checked=initialHighlightEnabled;highlightEnabled.AccessibleName="启用游戏内重点词高亮";highlightEnabled.Margin=new Padding(0,2,0,8);language.Controls.Add(highlightEnabled);
        language.Controls.Add(Muted("每行一个词或短语；在原文和译文中按字面匹配，不改写聊天内容。最多 20 个，每个最多 32 字。"));
        highlightKeywordsEditor.Multiline=true;highlightKeywordsEditor.AcceptsReturn=true;highlightKeywordsEditor.ScrollBars=ScrollBars.Vertical;highlightKeywordsEditor.WordWrap=true;highlightKeywordsEditor.Height=72;highlightKeywordsEditor.Dock=DockStyle.Top;highlightKeywordsEditor.MaxLength=1000;highlightKeywordsEditor.AccessibleName="重点词列表，每行一个";highlightKeywordsEditor.Text=initialHighlightKeywords;highlightKeywordsEditor.Margin=new Padding(0,2,0,8);language.Controls.Add(highlightKeywordsEditor);
        var colorRow=new FlowLayoutPanel {AutoSize=true,Dock=DockStyle.Top,WrapContents=true,Margin=Padding.Empty};colorRow.Controls.Add(Label("高亮颜色"));highlightColor.DropDownStyle=ComboBoxStyle.DropDownList;highlightColor.Width=130;highlightColor.AccessibleName="重点词颜色";highlightColor.Items.AddRange(new object[]{"金色","青色","粉色","绿色"});highlightColor.SelectedIndex=initialHighlightColor=="cyan"?1:initialHighlightColor=="pink"?2:initialHighlightColor=="green"?3:0;highlightColor.DrawMode=DrawMode.OwnerDrawFixed;highlightColor.DrawItem+=DrawHighlightColor;colorRow.Controls.Add(highlightColor);language.Controls.Add(colorRow);
        saveLocalLanguage.Text="保存并应用";saveLocalLanguage.MinimumSize=new Size(132,38);saveLocalLanguage.Margin=new Padding(0,8,0,4);language.Controls.Add(saveLocalLanguage);
        localLanguageStatus.AutoSize=true;localLanguageStatus.ForeColor=Theme.Muted;localLanguageStatus.Margin=new Padding(0,4,0,8);localLanguageStatus.Text=personalGlossaryLoadWarning??(GameGlossary.TermsSummary+" 个人术语 "+GameGlossary.PersonalEntryCount+" 条；重点词高亮默认关闭。");language.Controls.Add(localLanguageStatus);
    }
    void DrawHighlightColor(object sender,DrawItemEventArgs e) {
        e.DrawBackground();if(e.Index<0)return;Color[] swatches={Color.FromArgb(255,215,0),Color.FromArgb(0,220,220),Color.FromArgb(240,130,180),Color.FromArgb(110,220,145)};
        using(var brush=new SolidBrush(swatches[e.Index]))e.Graphics.FillRectangle(brush,e.Bounds.Left+4,e.Bounds.Top+5,14,Math.Max(8,e.Bounds.Height-10));
        TextRenderer.DrawText(e.Graphics,highlightColor.Items[e.Index].ToString(),highlightColor.Font,new Rectangle(e.Bounds.Left+24,e.Bounds.Top,e.Bounds.Width-24,e.Bounds.Height),ForeColor,TextFormatFlags.VerticalCenter|TextFormatFlags.Left);e.DrawFocusRectangle();
    }
    SoftButton Disclosure(string title) {
        return new SoftButton {Text="展开"+title,Disclosure=true,AccessibleName=title,AutoSize=false,Dock=DockStyle.Top,Height=49,Margin=new Padding(0,0,0,9),Font=new Font(Font.FontFamily,10.5f,FontStyle.Bold)};
    }
    TableLayoutPanel Expandable(Control parent,string title) {
        var toggle=Disclosure(title);parent.Controls.Add(toggle);
        var card=new SoftCard {Visible=false};var content=Table();card.Controls.Add(content);parent.Controls.Add(card);
        toggle.Click+=delegate {card.Visible=!card.Visible;toggle.Text=(card.Visible?"收起":"展开")+title;ReflowReading();};return content;
    }
    void BuildDraftRecovery(Control parent) {
        var draft=Card(parent,"发言备用处理");draft.Controls.Add(Muted("平时在游戏插件内输入并查看进度。只有填入遇到问题时，才需要在这里复制译文或取消等待。"));
        draftState.AutoSize=true;draftState.ForeColor=Theme.Accent;draftState.Text="等待游戏内的发言请求。请先在首页开始翻译，并保持助手运行。";draftState.Margin=new Padding(0,8,0,14);draft.Controls.Add(draftState);
        draft.Controls.Add(Label("游戏内提交的中文"));
        draftInput.Multiline=true;draftInput.ReadOnly=true;draftInput.ScrollBars=ScrollBars.Vertical;draftInput.WordWrap=true;draftInput.MaxLength=1500;draftInput.Height=64;draftInput.Dock=DockStyle.Top;draftInput.BackColor=Theme.Canvas;draftInput.Margin=new Padding(0,2,0,10);draftInput.AccessibleName="游戏内提交的中文，只读";draft.Controls.Add(draftInput);
        draft.Controls.Add(Label("最近一条译文"));draftPreview.Multiline=true;draftPreview.ReadOnly=true;draftPreview.ScrollBars=ScrollBars.Vertical;draftPreview.WordWrap=true;draftPreview.Height=108;draftPreview.Dock=DockStyle.Top;draftPreview.BackColor=Theme.Canvas;draftPreview.AccessibleName="聊天译文预览";draft.Controls.Add(draftPreview);
        var actions=new FlowLayoutPanel {AutoSize=true,Dock=DockStyle.Top,WrapContents=true,Margin=new Padding(0,14,0,0)};draftCopy.Text="复制译文";draftFill.Text="再次填入游戏";draftCancel.Text="取消等待";actions.Controls.Add(draftCopy);actions.Controls.Add(draftFill);actions.Controls.Add(draftCancel);draft.Controls.Add(actions);
        draft.Controls.Add(Muted("填入前请正常打开游戏原生聊天栏，检查后手动发送。取消等待后，已填入的文字请在游戏内自行检查。"));
    }
    void BuildHelp(TabPage page) {
        var body=Page(page);var quick=Card(body,"三步开始");quick.Controls.Add(new QuickStartIllustration());
        quick.Controls.Add(Muted("首次安装或升级：先退出旧助手和游戏，打开新版 EXE，选好服务并回到“运行状态”点击开始，等安装完成后再进游戏。日常可先开游戏或助手；请保持 EXE 已开始并持续运行。"));
        quick.Controls.Add(Label("游戏里完成日常操作"));quick.Controls.Add(Muted("阅读译文、输入中文、选择俄语／英语，以及调整字号、主题和窗口大小，都在游戏插件内完成。默认隐藏底部输入框；点顶栏“发言”临时打开，或在“更多 → 设置”开启“显示输入框”常驻显示。译文就绪后打开原生聊天栏，检查频道和内容，再手动发送。"));
        var tips=Expandable(body,"常见问题");
        tips.Controls.Add(Label("没有面板或没有译文？"));tips.Controls.Add(Muted("勾选 “巫师之怒聊天翻译”和“巫师之怒翻译同步”两个模块，并开启用户插件日志，确认助手已开始；首次安装可能需要重启游戏。免费服务失败时可暂停后换服务；DeepSeek 请检查密钥与余额。"));
        tips.Controls.Add(Label("已有旧插件，如何升级？"));tips.Controls.Add(Muted("先从托盘菜单选择“退出助手”，并退出游戏。打开新版 EXE，点击“开始翻译”或“安装并开始翻译”，等待安装完成，再启动游戏勾选 “巫师之怒聊天翻译”和“巫师之怒翻译同步”两个模块，并开启用户插件日志。单纯替换或打开 EXE 不会更新游戏里的插件；旧助手仍在后台时，双击新版可能只唤起旧窗口。"));
        tips.Controls.Add(Label("旧插件与译文会怎样？"));tips.Controls.Add(Muted("正常升级保留已有译文和旧文件备份，无需先卸载。有完整安装记录的 ChatBridgeReturn 会自动迁移，之后请重启游戏并启用新名称；更早的 ChatBridge 不会自动删除，请在游戏中停用，避免重复面板。"));
        tips.Controls.Add(Label("先开游戏还是先开助手？"));tips.Controls.Add(Muted("首次安装和升级建议先在新版 EXE 点开始，安装完成后再进游戏。以后日常两种顺序都可以：助手先开会等待游戏，游戏先开则在助手点开始后连接。两种情况都需要启用游戏插件与用户插件日志，并保持助手运行；程序不会自动启动或重启游戏。"));
        tips.Controls.Add(Label("如何查看聊天里的装备属性？"));tips.Controls.Add(Muted("在游戏插件的原文或译文中，将鼠标移到彩色装备名上，或用鼠标左键点击，可查看游戏原生装备属性。旧消息、已失效装备或接口不可用时仍显示品质颜色和括号，可能无法点击；更新后请用新收到的装备消息测试。"));
        tips.Controls.Add(Label("阅读显示与滚动"));tips.Controls.Add(Muted("游戏“设置”中可分别开关时间戳、频道与昵称；时间戳默认关闭，旧消息没有采集时间时不补造时间。用字号减号／加号按 2 调整至 14—30，默认 22；用鼠标滚轮或右侧滚动条浏览历史。用鼠标左键拖动顶栏即可移动窗口，拖右下角调整大小。看到“已锁定”时，在“更多”里解锁窗口。"));
        tips.Controls.Add(Label("能替代原生聊天框吗？"));tips.Controls.Add(Muted("阅读区提供综合、玩家、系统、NPC、战斗五个入口；综合默认隐藏日常进展、物品刷屏和战斗记录。中文玩家消息及系统、NPC 原文直接显示，不占翻译队列。消息逐类接入，不代表原生完整历史或所有类别零漏读。Enter 仍打开官方输入框，频道、私聊对象和手动发送由游戏处理。"));
        tips.Controls.Add(Label("关闭后继续使用"));tips.Controls.Add(Muted("选择后台运行，双击托盘图标恢复窗口。真正退出会停止新的翻译与发言处理。"));
        var apiGuide=Expandable(body,"DeepSeek 密钥教程");
        apiGuide.Controls.Add(new QuickStartIllustration(true));
        apiGuide.Controls.Add(Label("01  打开官方 API 平台并登录账号"));
        apiGuide.Controls.Add(Label("02  在 API Keys 页面创建密钥，并立即复制保存"));
        apiGuide.Controls.Add(Label("03  返回“服务设置”，选择 DeepSeek 后粘贴密钥"));
        apiGuide.Controls.Add(Muted("API 使用按 DeepSeek 账号用量计费；密钥请勿分享。助手可选择仅本机加密记住。"));
        var apiPortal=new LinkLabel {Text="前往 DeepSeek API Keys ↗",AutoSize=true,LinkColor=Theme.Accent,ActiveLinkColor=Color.FromArgb(42,64,170),Margin=new Padding(0,6,0,4),AccessibleName="打开 DeepSeek API Keys"};apiPortal.Links.Add(0,apiPortal.Text.Length);apiPortal.LinkClicked+=delegate {OpenDeepSeekApi();};apiGuide.Controls.Add(apiPortal);
        var services=Expandable(body,"服务说明");services.Controls.Add(Muted("免费服务无需密钥；实际速度取决于网络、额度和排队，不会自动转为付费。"));foreach(string provider in TranslationServices.ProviderIds) {services.Controls.Add(Label(TranslationServices.ChoiceLabel(provider)));services.Controls.Add(Muted(TranslationServices.Description(provider)));}
        detailsToggle=Disclosure("故障排查");body.Controls.Add(detailsToggle);
        runtimeDetails=new SoftCard {Visible=false};var detailsBody=Table();runtimeDetails.Controls.Add(detailsBody);body.Controls.Add(runtimeDetails);BuildDraftRecovery(detailsBody);
        detailsBody.Controls.Add(Muted("运行详情供本机排查。导出诊断采用独立字段白名单，不读取正文、密钥或日志。"));status.Multiline=true;status.ReadOnly=true;status.ScrollBars=ScrollBars.Vertical;status.Dock=DockStyle.Top;status.Height=190;status.BackColor=Color.White;status.Font=new Font(Font.FontFamily,10);detailsBody.Controls.Add(status);
        var actions=new FlowLayoutPanel {AutoSize=true,Dock=DockStyle.Top,WrapContents=true};serviceTest.Text="测试所选服务";uninstall.Text="卸载插件";actions.Controls.Add(serviceTest);actions.Controls.Add(uninstall);diagnosticExport.Text="导出脱敏诊断";diagnosticExport.AccessibleName="导出仅含状态与计数的 JSON 诊断";actions.Controls.Add(diagnosticExport);detailsBody.Controls.Add(actions);
        diagnosticSummary.AutoSize=true;diagnosticSummary.ForeColor=Theme.Muted;diagnosticSummary.Font=new Font(Font.FontFamily,10);detailsBody.Controls.Add(diagnosticSummary);
        detailsBody.Controls.Add(Muted("诊断包含同步状态、重试次数和最近一次服务失败的类别、HTTP 状态码与距今秒数。不含聊天、昵称、密钥、游戏路径或错误原文。不会自动上传，覆盖时保留 .previous 副本。"));
        diagnosticsSavePath=ChooseDiagnosticsPath;diagnosticExport.Click+=delegate {ExportDiagnostics();};detailsBody.Controls.Add(Muted("测试会发送一句固定示例，DeepSeek 按账户用量计费。卸载会保留可恢复副本。"));
        detailsToggle.Click+=delegate {runtimeDetails.Visible=!runtimeDetails.Visible;detailsToggle.Text=runtimeDetails.Visible?"收起故障排查":"展开故障排查";ReflowReading();};
    }
    void BuildAbout(TabPage page) {
        var body=Page(page);var project=Card(body,"LB_Allods_ChatBridge");
        aboutVersion.Text="当前版本  "+Distribution.Version;aboutVersion.AutoSize=true;aboutVersion.ForeColor=Theme.Accent;aboutVersion.Font=new Font(Font.FontFamily,11,FontStyle.Bold);aboutVersion.Margin=new Padding(0,0,0,10);project.Controls.Add(aboutVersion);
        var purpose=Label("项目初衷");purpose.Font=new Font(Font.FontFamily,11,FontStyle.Bold);purpose.Margin=new Padding(0,2,0,4);project.Controls.Add(purpose);
        project.Controls.Add(Muted("希望中文玩家在巫师之怒中更方便地阅读外文聊天、参与队伍交流。让阅读和发言留在游戏内，EXE 负责后台翻译，减少来回切换。"));
        projectLink=ProjectLink(Distribution.ProjectUrl,Distribution.ProjectUrl,"打开项目 GitHub 主页");projectLink.Font=new Font(Font.FontFamily,10);projectLink.Margin=new Padding(0,6,0,8);project.Controls.Add(projectLink);
        var links=new FlowLayoutPanel {AutoSize=true,Dock=DockStyle.Top,WrapContents=true,Margin=Padding.Empty};
        links.Controls.Add(ProjectLink("版本下载与完整记录 ↗",Distribution.ProjectUrl+"/releases","打开已发布版本下载与更新记录"));links.Controls.Add(ProjectLink("反馈问题与建议 ↗",Distribution.ProjectUrl+"/issues","打开项目问题反馈"));project.Controls.Add(links);
        var changes=Card(body,"本次更新 · "+Distribution.Version);
        changes.Controls.Add(Muted("物品图标定位完成后再扫描并保存图标池状态，避免大消息处理中反复扫描。"));
        changes.Controls.Add(Muted("窗口拉伸预览最多每 100 毫秒重排一次，松开时仍保留最后调整的尺寸。"));
        changes.Controls.Add(Muted("聊天事件初始化异常在插件回调边界内处理，并记录脱敏事件诊断。"));
        changes.Controls.Add(Muted("单帧物品图标定位继续限制在八个以内，避免大批量图标拖慢游戏帧率。"));
        changes.Controls.Add(Muted("同步延迟按游戏和助手的心跳往返计算，空闲时也更新。点游戏顶栏的状态可查看采样时间。"));
        changes.Controls.Add(Muted("同步中断时自动重试。切换服务期间，上一项服务的额度错误不会取消已选好的可用服务。"));
        changes.Controls.Add(Muted("译文仍填入官方聊天栏，由自己核对并发送。"));
        changes.Controls.Add(Muted("升级后请点击“开始翻译”更新两个插件，再重启游戏。"));
        aboutHistory=Expandable(body,"历史更新记录");
        string[] versions={
            "1.5.5 · 游戏术语与短句",
            "1.5.4 · 实时阅读与草稿保护",
            "1.5.3 · 连接与服务状态同步",
            "1.5.2 · 独立刷新与图标稳定",
            "1.5.1 · 物品图标刷新恢复",
            "1.5.0 · 顶部新消息数量与跳转",
            "1.4.9 · 阅读导航与新消息提示",
            "1.4.8 · 复制与提示修复",
            "1.4.7 · 系统消息完善",
            "1.4.6 · 货币现有数量",
            "1.4.5 · 刷新稳定性与翻译恢复",
            "1.4.4 · 界面显示与文字换行",
            "1.4.3 · 界面样式调整",
            "1.4.2 · 版本显示与顶栏调整",
            "1.4.1 · 界面布局与未读消息",
            "1.4.0 · 常用筛选与消息浏览",
            "1.3.13–1.3.20 · 界面与聊天显示",
            "1.3.6–1.3.12 · 聊天显示与图标调整",
            "1.3.0–1.3.5 · 物品图标接入",
            "1.2.7–1.2.9 · 会话物品图标",
            "1.2.0–1.2.6 · 阅读体验与消息内容",
            "1.1.0–1.1.1 · 分类阅读与实时消息",
            "1.0.11–1.0.14 · 阅读设置与装备提示",
            "1.0.7–1.0.10 · 全频道翻译与主题",
            "1.0.0–1.0.5 · 助手与后台运行",
            "0.9.11–0.9.12 · 中文发言",
            "0.9.5–0.9.10 · 阅读外观与帮助",
        };
        string[] notes={
            "扩充俄语职业简称、副本指令、组队交易、装备与活动术语；完整词句本地精确命中，歧义词为 AI 提供上下文提示。",
            "新聊天先显示原文，译文返回后在原位置接管；小窗口提供紧凑导航与更多菜单，修复装备消息附近的漏句、重复和顺序异常，改善未读、搜索及复制，保护取消或断线后的中文草稿，减少重复排版。",
            "修复偶发的“连接未确认”与翻译服务显示不同步，改善长时间运行及暂停恢复后的消息接收。",
            "保持聊天窗口开启，译文独立刷新，减少物品图标和标题闪烁。",
            "改进物品图标缓存与刷新后的恢复。",
            "顶部显示新消息数量，点击直达最新；移除底部重复提示，保留醒目颜色与收起栏数量。",
            "滚动条提供顶部与底部箭头，移除重复翻页按钮，增加聊天显示空间；新消息数量改为醒目金色。",
            "支持游戏内一键复制名字、原文和译文；区分翻译服务与助手连接提醒，修正物品动作提示。",
            "补充货币数量上限、成长红利、升级剩余、声望与灵魂经验；完善好友、公会消息和相关颜色。",
            "特殊货币变动消息增加变动后的现有数量。",
            "修复标题与物品图标刷新闪烁，改善连接与翻译服务状态同步，服务恢复后重试未完成消息。",
            "修复游戏内界面无法正常显示的问题，改善窄窗口文字换行，保留版本号和顶部清屏按钮。",
            "增加品牌标识、扁平分类标签和消息分隔线。",
            "恢复标题版本号与顶部清屏按钮，改善窄窗口文字显示并调整石墨蓝界面。",
            "调整游戏内界面布局，收起面板显示未读数量，状态栏显示当前翻译服务。",
            "增加队伍、公会和私聊快捷筛选，调整消息滚动、翻页及物品显示。",
            "重整助手与游戏内设置界面，持续改进聊天阅读和物品图标显示、间距、换行及刷新体验，并完善翻译服务切换与状态提示。",
            "修正聊天正文与采集显示问题，调整物品间距、换行及图标刷新复用。",
            "接入聊天物品图标，调整文字测量和图标位置，并处理无图标物品的间距。",
            "加入当前游戏会话的物品图标，改进图标排列、换行和分页显示。",
            "完善频道颜色和统一阅读，改进未读跳转、清屏及钱币显示；增加经验、命运奖励和物品数量，并优化长消息处理。",
            "整合阅读分类，增加物品、特殊货币和任务提醒，改进连接状态与底栏布局。",
            "增加字号、时间、频道设置和分类阅读；改进系统消息、滚动条及装备交互。",
            "扩展到全频道翻译，加入主题与个人词条；改善装备显示、保留品质颜色并支持原生提示。",
            "整理助手主界面、系统托盘和退出流程；增加窗口缩放记忆、项目介绍、词库、缓存和运行状态。",
            "支持游戏内中文翻译并填入原生聊天框；可取消或超时结束，不会自动发送。",
            "增加字号、主题、昵称和紧凑阅读设置，加入图文帮助与多行阅读，并改为单 EXE 分发。",
        };
        for(int i=0;i<versions.Length;i++) {var title=Label(versions[i]);title.Font=new Font(Font.FontFamily,11,FontStyle.Bold);title.Margin=new Padding(0,i==0?0:8,0,4);aboutHistory.Controls.Add(title);aboutHistory.Controls.Add(Muted(notes[i]));}
    }
    LinkLabel ProjectLink(string text,string url,string accessibleName) {
        var link=new LinkLabel {Text=text,AutoSize=true,LinkColor=Theme.Accent,ActiveLinkColor=Color.FromArgb(42,64,170),VisitedLinkColor=Theme.Accent,Margin=new Padding(0,2,18,4),AccessibleName=accessibleName,Tag=url};
        link.Links.Add(0,link.Text.Length);link.LinkClicked+=delegate {if(fixtureMode)return;try {System.Diagnostics.Process.Start(new ProcessStartInfo(url) {UseShellExecute=true});}catch {MessageBox.Show(this,"无法自动打开浏览器，请手动访问："+Environment.NewLine+url,"打开项目地址",MessageBoxButtons.OK,MessageBoxIcon.Information);}};return link;
    }
    void ShowRecovery() {tabs.SelectedIndex=2;runtimeDetails.Visible=true;detailsToggle.Text="收起故障排查";ReflowReading();}
    void ShowServiceSettings() {tabs.SelectedIndex=1;ReflowReading();}
    void OpenDeepSeekApi() {try {System.Diagnostics.Process.Start(new ProcessStartInfo("https://platform.deepseek.com/api_keys") {UseShellExecute=true});}catch(Exception ex) {Say("无法自动打开浏览器，请手动访问 https://platform.deepseek.com/api_keys。"+ex.Message);}}
    void ApplyReadingChoice() {settingsRevision=Math.Max(settingsRevision+1,(long)(DateTime.UtcNow-new DateTime(1970,1,1)).TotalMilliseconds);SavePreferences();PublishReading();}

    void UpdateKeyState() {bool valid=DeepSeekSettings.ValidKey(key.Text.Trim());keyState.Text=valid?"密钥已填好 · 开始时自动保存选择":"粘贴 DeepSeek 平台创建的 API 密钥即可";keyState.ForeColor=valid?Color.FromArgb(38,131,103):Theme.Muted;UpdateHome();}
    string Provider {get {return providerChoice.SelectedIndex>=0&&providerChoice.SelectedIndex<TranslationServices.ProviderIds.Length?TranslationServices.ProviderIds[providerChoice.SelectedIndex]:TranslationServices.DefaultProvider;}}
    void SelectProvider(string provider) {providerChoice.SelectedIndex=Array.IndexOf(TranslationServices.ProviderIds,TranslationServices.NormalizeProvider(provider));}
    void UpdateProvider() {bool deep=TranslationServices.RequiresKey(Provider);keyArea.Visible=deep;providerHint.Text=TranslationServices.Description(Provider);privacyNotice.Text="开始后，俄语／英语候选玩家聊天发送到 "+TranslationServices.DisplayName(Provider)+(deep?"，按账户用量计费；中文、其他文字脚本、系统及 NPC 保留原文。":"；不会自动转付费，中文、其他文字脚本、系统及 NPC 保留原文。");UpdateKeyState();ReflowReading();}
    string PublishRows(string root,IList<Row> values,bool enabled) {
        EnsureReaderClipboardRoot(root);UpdateReaderClipboardClock(DateTime.UtcNow);
        ComposeStatus compose=String.Equals(root,composeStatusRoot,StringComparison.OrdinalIgnoreCase)?composeStatus:null;
        GameDraft draft=enabled&&pendingDraft!=null&&DateTime.UtcNow<pendingDraftExpiresUtc&&String.Equals(root,pendingDraftRoot,StringComparison.OrdinalIgnoreCase)&&pendingDraft.CanPublish(compose)?pendingDraft:null;
        DateTime now=DateTime.UtcNow;string queueState=!enabled?"paused":activeAutomaticRow!=null?"processing":buffer.Count>0?"waiting":"idle";
        bool connected=HasGameConnection(root,enabled,now)&&DeliveryFresh();long gamePublishedAtMs=0;bool gameClockConfirmed=connected&&TryGamePublicationClock(root,enabled,now,out gamePublishedAtMs);
        long processingStartedAtMs=enabled&&activeAutomaticRow!=null&&activeAutomaticStartedUtc!=DateTime.MinValue?Math.Min(Bridge.UnixMilliseconds(now),Bridge.UnixMilliseconds(activeAutomaticStartedUtc)):0;
        var retained=new List<Row>();
        string revision;try {revision=Bridge.Publish(root,values,enabled,true,(int)refreshSeconds.Value,(int)fontSize.Value,settingsRevision,draft,compose,String.Equals(root,serviceStatusRoot,StringComparison.OrdinalIgnoreCase)?serviceStatus:null,new List<int>(buffer.Channels.Keys),null,channelRevision,highlightRevision,initialHighlightEnabled,initialHighlightKeywords,initialHighlightColor,buffer.Count,buffer.Capacity,buffer.OldestWaitSeconds(now),queueState,initialShowTimestamp,initialShowChannel,initialShowNickname,connected,processingStartedAtMs,retained,gameClockConfirmed,gamePublishedAtMs,readerHistoryLimit,readerNotifications,Provider,gameProviderAckRevision,readerClipboard,gameProviderAckRequestId,gameClockConfirmed?gameClockSampleMs:0);}
        catch(IOException) {publicationWriteFailed=queueStatusPublishPending=true;throw;}
        catch(UnauthorizedAccessException) {publicationWriteFailed=queueStatusPublishPending=true;throw;}
        publicationWriteFailed=false;
        if(readerClipboard.GamePublishedAtMs>0)readerClipboardClockPublishedUtc=now;
        var mutable=values as List<Row>;if(mutable!=null) {mutable.Clear();mutable.AddRange(retained);}
        lastPublishedQueueDepth=enabled?buffer.Count:0;lastPublishedQueueState=queueState;lastPublishedAssistantConnected=connected;nextQueueAgePublishUtc=now.AddSeconds(5);queueStatusPublishPending=false;
        if(String.Equals(root,currentRoot,StringComparison.OrdinalIgnoreCase))servicePublishPending=false;
        if(draft==null&&String.Equals(root,draftCleanupRoot,StringComparison.OrdinalIgnoreCase)) {draftCleanupRoot=null;draftState.Text=draftCleanupMessage;UpdateDraftControls();}
        return revision;
    }
    bool HasGameConnection(string root,bool enabled,DateTime now) {
        double age=(now-lastGameSeenUtc).TotalSeconds;
        return enabled&&!closing&&gameReady&&String.Equals(root,currentRoot,StringComparison.OrdinalIgnoreCase)&&lastGameSeenUtc!=DateTime.MinValue&&age>=0&&age<=35;
    }
    void ClearGameClockSample() {gameClockSampleMs=0;gameClockSampleReceivedUtc=DateTime.MinValue;gameClockSampleRoot=gameClockSampleRevision=null;gameClockSampleEpoch=-1;}
    bool TryGamePublicationClock(string root,bool enabled,DateTime now,out long gamePublishedAtMs) {
        gamePublishedAtMs=0;
        if(!HasGameConnection(root,enabled,now)||gameClockSampleMs<=0||gameClockSampleMs>ChatObjects.MaximumSafeInteger||gameClockSampleReceivedUtc==DateTime.MinValue||gameClockSampleEpoch!=captureEpoch||!String.Equals(root,gameClockSampleRoot,StringComparison.OrdinalIgnoreCase)||!IsActiveRevision(gameClockSampleRevision))return false;
        double age=(now-gameClockSampleReceivedUtc).TotalMilliseconds;
        if(age<0||age>35000)return false;
        long elapsed=(long)age;if(gameClockSampleMs>ChatObjects.MaximumSafeInteger-elapsed)return false;
        gamePublishedAtMs=gameClockSampleMs+elapsed;return true;
    }
    void ClearDisconnectedCompose(string message) {
        if(queuedCompose==null&&activeCompose==null&&pendingDraftComposeId==null)return;
        CancelCompose(message);
        if(pendingDraftComposeId!=null)DiscardDraft(message,false);
        PublishCompose();
    }
    void LoseGameConnection(string message) {
        gameReady=false;lastGameSeenUtc=DateTime.MinValue;deliveryTransitMs=0;ClearGameClockSample();InvalidateCaptureSession();ClearDisconnectedCompose(message);
    }
    void ExpireGameConnection(DateTime now) {if(gameReady&&!HasGameConnection(currentRoot,capture.Checked,now))LoseGameConnection("游戏连接已超时，已取消等待；请重新点击翻译。");}
    void ObserveGameHeartbeat(string line,DateTime receivedUtc) {
        var heartbeat=Regex.Match(line,@"CBRETURN\|HEARTBEAT\|([a-zA-Z0-9]+)\|([01])(?:\|([0-9]{1,16}))?[ \t\r]*$");
        if(currentRoot==null||!capture.Checked||closing||!heartbeat.Success||!IsActiveRevision(heartbeat.Groups[1].Value))return;
        if(heartbeat.Groups[2].Value!="1") {LoseGameConnection("游戏连接已断开，已取消等待；请连接后重新点击翻译。");return;}
        confirmedRevision=heartbeat.Groups[1].Value;AcknowledgePublication(confirmedRevision);gameReady=true;lastGameSeenUtc=receivedUtc;
        long gameNowMs;
        if(!heartbeat.Groups[3].Success||!Bridge.TryCapturedAt(heartbeat.Groups[3].Value,out gameNowMs)||gameNowMs<=0) {
            // A temporarily unavailable game clock can report zero. Keep the
            // last good anchor for one missed pulse, without renewing its age.
            long previous;
            if((receivedUtc-gameClockSampleReceivedUtc).TotalSeconds>10||!TryGamePublicationClock(currentRoot,true,receivedUtc,out previous))ClearGameClockSample();
            return;
        }
        // Echo a fresh probe in this tick's next publication, even with no chat.
        if(gameNowMs!=gameClockSampleMs)queueStatusPublishPending=true;
        gameClockSampleMs=gameNowMs;gameClockSampleReceivedUtc=receivedUtc;gameClockSampleRoot=currentRoot;gameClockSampleRevision=confirmedRevision;gameClockSampleEpoch=captureEpoch;
    }
    string CurrentQueueState() {return !capture.Checked?"paused":activeAutomaticRow!=null?"processing":buffer.Count>0?"waiting":"idle";}
    void PublishQueueStatusIfDue(bool force=false) {
        if(currentRoot==null||closing)return;DateTime now=DateTime.UtcNow;string state=CurrentQueueState();
        bool changed=buffer.Count!=lastPublishedQueueDepth||state!=lastPublishedQueueState||(HasGameConnection(currentRoot,capture.Checked,now)&&DeliveryFresh())!=lastPublishedAssistantConnected;
        bool ageDue=now>=nextQueueAgePublishUtc;
        if(!force&&!queueStatusPublishPending&&!changed&&!ageDue)return;
        try {RecordRevision(PublishRows(currentRoot,rows,capture.Checked),false);}
        catch(IOException) {queueStatusPublishPending=true;nextQueueAgePublishUtc=now.AddSeconds(1);}
        catch(UnauthorizedAccessException) {queueStatusPublishPending=true;nextQueueAgePublishUtc=now.AddSeconds(1);}
    }
    void PublishService() {
        if(initializing||currentRoot==null||closing)return;
        try {RecordRevision(PublishRows(currentRoot,rows,capture.Checked),false);servicePublishPending=false;}
        catch(IOException) {servicePublishPending=true;}catch(UnauthorizedAccessException) {servicePublishPending=true;}
    }
    void ClearServiceStatus(bool publish) {
        bool changed=serviceStatus!=null||servicePublishPending;serviceStatus=null;serviceStatusRoot=null;
        if(publish&&changed)PublishService();
        UpdateHome();
    }
    static bool PausesService(Exception error,string provider) {
        var failure=error as DeepSeekException;
        return failure!=null&&((TranslationServices.NormalizeProvider(provider)==TranslationServices.DeepSeekProvider&&(failure.Status==401||failure.Status==402))||failure.Kind==TranslationFailureKind.QuotaExhausted);
    }
    void ReportServiceFailure(Exception error,string provider,bool pause) {
        // Keep only a controlled classification, even after a successful switch
        // clears the active warning. Never retain the response or exception.
        var failure=error as DeepSeekException;
        lastServiceFailureMs=DeliveryNowMs;lastServiceProvider=provider;
        lastServiceFailure=RuntimeDiagnostics.ServiceFailure(provider,failure);
        lastServiceHttpStatus=failure==null?0:failure.HttpStatus;
        bool blocked=PausesService(error,provider);
        if(pause&&blocked&&capture.Checked) {
            // The old request can finish between timer ticks, after a switch
            // was logged but before the helper saw it. Consume one bounded
            // batch before pausing would invalidate that publication and epoch.
            if(busy&&currentRoot!=null&&!reading&&!closing)ReadGameLog();
            var request=pendingGameProviderSwitch;
            if(!IsCurrentProviderRequest(request)||request.Provider==provider||!ProviderConfigured(request.Provider))capture.Checked=false;
        }
        string message=TranslationServices.ComposeFailureMessage(error,provider);
        serviceStatus=new ServiceStatus {State=blocked?"error":"warning",Message=message};serviceStatusRoot=currentRoot;
        lastFailure=message;Say(message);PublishService();UpdateHome();
    }
    void DiscardDraft(string message,bool publish) {
        bool hadDraft=pendingDraft!=null;string root=pendingDraftRoot;
        if(hadDraft&&pendingDraftComposeId!=null&&composeStatus!=null&&composeStatus.Id==pendingDraftComposeId) {
            if(composeStatus.State=="ready"||composeStatus.State=="processing") {composeStatus.State="cancelled";composeStatus.Message=message;}
            composeStatus.DraftRevision=null;
        }
        pendingDraft=null;pendingDraftRoot=null;pendingDraftComposeId=null;
        if(hadDraft||drafting)draftState.Text=message;
        if(hadDraft) {draftCleanupRoot=root;draftCleanupMessage=message;}
        if(publish&&hadDraft&&currentRoot!=null)try {RecordRevision(PublishRows(currentRoot,rows,capture.Checked),false);}catch(Exception ex) {draftState.Text="未能清除待填入文件，正在重试；请检查游戏输入框。";Say(ex.Message);}
        if(!closing)UpdateDraftControls();
    }
    void QueueDraft(string text,string language="ru",string composeId=null) {
        if(draftCleanupRoot!=null)throw new IOException("正在清理上次草稿，请稍后重试。");
        if(composeId!=null&&(composeStatus==null||composeStatus.Id!=composeId||composeStatus.State!="ready"||!String.Equals(currentRoot,composeStatusRoot,StringComparison.OrdinalIgnoreCase)))throw new IOException("发言请求已结束，请重新点击翻译。");
        var draft=new GameDraft(text,language,composeId);draftPreview.Text=draft.Text;previewLanguage=draft.Language;pendingDraft=draft;pendingDraftRoot=currentRoot;pendingDraftComposeId=composeId;pendingDraftExpiresUtc=draft.ExpiresUtc;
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
    void ExpireDraft() {DateTime now=DateTime.UtcNow;if(pendingDraft!=null&&(now>=pendingDraftExpiresUtc||pendingDraft.RemainingMs(now)==0)) {if(pendingDraftComposeId!=null&&composeStatus!=null&&composeStatus.Id==pendingDraftComposeId) {composeStatus.State="failed";composeStatus.Message="90 秒内未收到游戏确认，请在助手复制译文或重试。";}DiscardDraft("90 秒内未收到游戏确认，已取消等待；请检查游戏输入框后重试。",true);}}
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
        if(activeCompose!=null) {activeCompose=null;CancelRequest();}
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
        if(!capture.Checked||!IsActiveRevision(request.Revision)||currentRoot==null)return;
        if(!composeSeen.Add(request.Id))return;composeSeenOrder.Enqueue(request.Id);if(composeSeenOrder.Count>512)composeSeen.Remove(composeSeenOrder.Dequeue());
        request.Root=currentRoot;request.Epoch=captureEpoch;
        bool replacingCompose=queuedCompose!=null||activeCompose!=null||pendingDraftComposeId!=null;
        if(replacingCompose) {
            CancelCompose("新的游戏内发言已排队，已取消上次等待。");
            if(pendingDraftComposeId!=null)DiscardDraft("旧发言草稿已取消，新的游戏内发言已排队。",true);
        }
        if(drafting)CancelRequest();
        if(!replacingCompose&&pendingDraft!=null)DiscardDraft("旧草稿已取消，新的游戏内发言已排队。",true);
        if(draftCleanupRoot!=null)draftCleanupMessage="旧草稿已取消，新的游戏内发言已排队。";
        AcknowledgePublication(request.Revision);gameReady=true;lastGameSeenUtc=DateTime.UtcNow;queuedCompose=request;draftInput.Text=request.Input;draftLanguage.SelectedIndex=request.Language=="en"?1:0;draftPreview.Clear();
        draftState.Text=draftCleanupRoot!=null?"游戏内中文发言已排队，正在清理旧草稿…":drafting?"游戏内中文发言已排队，正在取消上次翻译…":"游戏内中文发言已排队，等待翻译服务…";SetComposeState(request,"queued",draftState.Text);UpdateDraftControls();
    }
    void AdvanceChannelRevision() {long now=(long)(DateTime.UtcNow-new DateTime(1970,1,1)).TotalMilliseconds;channelRevision=Math.Max(Math.Min(channelRevision+1,MaximumChannelRevision-1),Math.Min(now,MaximumChannelRevision-1));}
    void PublishChannelState(bool advanceRevision=false) {
        if(currentRoot==null||closing)return;
        if(advanceRevision) {AdvanceChannelRevision();SavePreferences();}
        try {RecordRevision(PublishRows(currentRoot,rows,capture.Checked),false);channelStatePublishPending=false;if(lastFailure!=null&&lastFailure.StartsWith("频道状态暂未同步到游戏：",StringComparison.Ordinal))lastFailure=null;}
        catch(Exception ex) {channelStatePublishPending=true;lastFailure="频道状态暂未同步到游戏："+ex.Message;UpdateHome();}
    }
    void UpdateDraftControls() {
        bool idle=!busy&&!closing&&pendingDraft==null&&queuedCompose==null&&activeCompose==null&&draftCleanupRoot==null;
        draftTranslate.Enabled=idle&&capture.Checked&&currentRoot!=null&&String.Equals(currentRoot,SelectedRoot,StringComparison.OrdinalIgnoreCase);draftOnly.Enabled=idle;
        draftCancel.Enabled=!closing&&(drafting||pendingDraft!=null||queuedCompose!=null);draftInput.Enabled=draftLanguage.Enabled=!drafting&&queuedCompose==null;
        draftCopy.Enabled=!closing&&!drafting&&draftPreview.TextLength>0;draftFill.Enabled=draftTranslate.Enabled&&gameReady&&draftPreview.TextLength>0;
    }
    void PublishReading() {
        if(initializing||currentRoot==null||!String.Equals(currentRoot,SelectedRoot,StringComparison.OrdinalIgnoreCase))return;
        try {RecordRevision(PublishRows(currentRoot,rows,capture.Checked),false);Say("阅读设置已保存，下次游戏自动刷新时生效。");}
        catch(Exception ex) {ReportSettingsFailure(ex);UpdateHome();}
    }
    void ReportSettingsFailure(Exception error) {
        // A subsequent successful publication contains the same settings.
        // Keep write errors in the live delivery state, not a sticky alert.
        if(!publicationWriteFailed||!(error is IOException||error is UnauthorizedAccessException))lastFailure=error.Message;
        Say(error.Message);
    }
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
        if(Provider=="deepseek"&&!DeepSeekSettings.ValidKey(key.Text.Trim())) {lastFailure="请粘贴 DeepSeek 密钥，或切换为免费翻译。";ShowServiceSettings();key.Focus();UpdateHome();return;}
        lastFailure=null;SetBusy(true);
        try {if(Provider=="deepseek")DeepSeekSettings.StoreKey(credentialsFile,key.Text.Trim(),rememberKey.Checked);AttachRoot(SelectedRoot);}
        catch(UnauthorizedAccessException) {lastFailure="游戏目录暂时无法写入，请检查目录权限后再开始。";Say(lastFailure);}
        catch(Exception ex) {lastFailure=ex.Message;Say("暂未完成安装："+ex.Message);}
        finally {initializing=false;SetBusy(false);UpdateDiagnostics();}
    }
    void UpdateHome() {
        if(homeState.Parent==null)return;legacyHint.Visible=SelectedRoot!=null&&File.Exists(Path.Combine(SelectedRoot,"data","Mods","Addons","ChatBridge","AddonDesc.(UIAddon).xdb"));legacyHint.Text="检测到旧 ChatBridge。请在游戏中停用它，避免同时显示两个设置窗口。";bool found=SelectedRoot!=null,installed=currentRoot!=null&&String.Equals(currentRoot,SelectedRoot,StringComparison.OrdinalIgnoreCase);
        bool showServiceAlert=serviceStatus!=null&&(serviceStatusRoot==null||currentRoot==null||String.Equals(serviceStatusRoot,currentRoot,StringComparison.OrdinalIgnoreCase));
        finderHint.Text=discovering?"正在查找游戏…":found?"已找到游戏，下次自动选中":"没有找到时，选择含 bin 和 data 的游戏文件夹";
        start.Symbol=capture.Checked?Glyph.Pause:Glyph.Play;
        start.Text=capture.Checked?"暂停翻译":discovering?"正在查找…":!found?"选择游戏":InstalledRoot!=null?"开始翻译":"安装并开始翻译";
        bool synchronized=IsSynchronized(DateTime.UtcNow),deliveryPending=installed&&capture.Checked&&gameReady&&!synchronized;
        bool catchingUp=installed&&synchronized&&!DeliveryFresh(false);
        if(discovering) {homeState.Text="正在寻找游戏";homeDetail.Text="通常只需几秒，找到后会显示在游戏位置中。";}
        else if(installed&&publicationWriteFailed&&!gameReady) {
            homeState.Text=capture.Checked?"正在启动 · 译文同步受阻":"已暂停 · 游戏设置待同步";
            homeDetail.Text="游戏文件暂时无法更新，助手会自动重试。请检查文件占用和目录权限。";
        }
        else if(deliveryPending) {
            homeState.Text=publicationWriteFailed?"游戏日志在线 · 译文同步受阻":"游戏日志在线 · 等待同步确认";
            homeDetail.Text=publicationWriteFailed?"游戏文件暂时无法更新，助手会自动重试。请检查文件占用和目录权限。":
                RecentFeedIssue()??"已收到游戏日志，正在等待游戏确认近期发布的快照。";
        }
        else if(showServiceAlert) {homeState.Text=installed&&synchronized?"助手已连接 · 翻译服务需处理":installed&&!capture.Checked?"翻译已暂停 · 服务需处理":"翻译服务需处理";homeDetail.Text="查看下方服务提醒。暂停后可在服务设置中更换翻译服务。";}
        else if(lastFailure!=null) {homeState.Text="还差一步";homeDetail.Text=lastFailure;}
        else if(!installed) {homeState.Text=!found?"先找到游戏":Provider=="deepseek"&&!DeepSeekSettings.ValidKey(key.Text.Trim())?"填好密钥就能开始":"准备好了";homeDetail.Text=!found?"请选择包含 bin 和 data 的游戏文件夹。助手会记住这个位置。":Provider=="deepseek"&&!DeepSeekSettings.ValidKey(key.Text.Trim())?"在服务设置中填写 DeepSeek 密钥，也可以切换到免费服务。":"开始后将自动安装插件。首次进游戏时，请启用聊天翻译和翻译同步两个模块。";}
        else if(!capture.Checked) {homeState.Text="已暂停";homeDetail.Text="点开始即可继续。游戏内设置会在下一次自动刷新时生效。";}
        else if(!gameReady) {homeState.Text="等待游戏连接";homeDetail.Text=RecentFeedIssue()??(migratedLegacy?"旧版已迁移。请重启游戏，启用 ":"请在游戏插件管理中启用 ")+"“巫师之怒聊天翻译”和“巫师之怒翻译同步”两个模块，并开启用户插件日志。";}
        else if(catchingUp) {homeState.Text="游戏日志在线 · 正在同步";homeDetail.Text="本次回执比平时慢，助手会自动检查同步进度。";}
        else {homeState.Text=busy?"正在翻译…":"已连接 · 翻译运行中";homeDetail.Text=buffer.Count>0&&DateTime.UtcNow<next?TranslationServices.DisplayName(Provider)+" 正在排队，请求至少间隔 "+TranslationServices.MinimumIntervalSeconds(Provider)+" 秒；游戏每 "+refreshSeconds.Value+" 秒检查已有译文。":"使用 "+TranslationServices.DisplayName(Provider)+"；游戏每 "+refreshSeconds.Value+" 秒检查已有译文。在线翻译时间另计，阅读历史时继续同步并保留当前位置。";}
        homeState.ForeColor=showServiceAlert||deliveryPending||catchingUp||installed&&publicationWriteFailed?Color.FromArgb(142,84,17):lastFailure!=null?Color.FromArgb(166,64,54):installed&&synchronized?Color.FromArgb(38,131,103):Theme.Accent;
        homeService.Text=TranslationServices.DisplayName(Provider);
        string path=found?SelectedRoot:discovering?"正在自动查找…":"尚未选择";
        if(homeGame.Text!=path) {homeGame.Text=path;tips.SetToolTip(homeGame,path);tips.SetToolTip(candidates,path);}
        homeServiceAlert.Visible=showServiceAlert;
        if(showServiceAlert) {homeServiceAlert.Text="翻译服务提醒  ·  "+serviceStatus.Message;homeServiceAlert.ForeColor=Color.FromArgb(142,84,17);homeServiceAlert.BackColor=Color.FromArgb(255,244,222);}
        numbers.UpdateCounts(buffer.Translated,buffer.Count,cacheHits,buffer.Dropped);if(lifetime!=null)lifetime.RefreshStatus(); // Geometry changes and opening a section reflow the text; plain heartbeat ticks do not.
    }
    static void WrapLabels(Control parent) {foreach(Control control in parent.Controls) {if(control.AutoSize&&(control is Label||control is CheckBox)) {var maximum=new Size(Math.Max(90,parent.ClientSize.Width-parent.Padding.Horizontal-control.Margin.Horizontal-8),0);if(control.MaximumSize!=maximum)control.MaximumSize=maximum;}if(control.HasChildren)WrapLabels(control);}}
    void ReflowReading() {if(reflowing||IsDisposed)return;reflowing=true;try {
        if(shell.ColumnStyles.Count>0) {
            float scale=1f;
            if(IsHandleCreated)using(var g=CreateGraphics())scale=g.DpiX/96f;
            bool small=ClientSize.Width<840*scale||ClientSize.Height<610*scale;
            int side=(int)((small?161:188)*scale),edge=(int)((small?15:28)*scale);
            int top=(int)((small?74:92)*scale);
            if(shell.ColumnStyles[0].Width!=side)shell.ColumnStyles[0].Width=side;
            if(shell.RowStyles[0].Height!=top)shell.RowStyles[0].Height=top;
            shell.GetControlFromPosition(1,0).Margin=new Padding(edge,0,edge,0);
            tabs.Margin=new Padding(edge,0,edge,0);
            shell.PerformLayout();
            int inset=(int)((small?15:27)*scale);
            int portrait=Math.Max(inset,Math.Min((int)(312*scale),Math.Min((int)(hero.Width*.41),hero.Width-(int)((small?321:395)*scale))));
            hero.Padding=new Padding(inset,inset,portrait,inset);
            homeDetail.Margin=new Padding(0,0,0,(int)((small?10:20)*scale));
            numbers.Height=(int)((small?68:86)*scale);
            int spacing=(int)((small?9:14)*scale);
            hero.Margin=statsCard.Margin=settingsSummary.Margin=new Padding(0,0,0,spacing);
            statsCard.Padding=new Padding((int)((small?4:9)*scale));
            int pad=(int)((small?10:19)*scale),padh=(int)((small?15:22)*scale);
            settingsSummary.Padding=new Padding(padh,pad,padh,pad);
            int rowPad=(int)((small?4:11)*scale);
            foreach(var row in environmentRows)row.Margin=new Padding(0,rowPad,0,rowPad);
        }
        WrapLabels(this);PerformLayout();
    }finally {reflowing=false;}}
    UiPreferences ReadPreferences() {
        try {string file=preferencesFile;if(file!=null&&!File.Exists(file))file=Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),"ChatBridgeReturn","preferences.json");if(file!=null&&File.Exists(file)&&new FileInfo(file).Length<65536)return new JavaScriptSerializer().Deserialize<UiPreferences>(File.ReadAllText(file))??new UiPreferences();}catch {}return new UiPreferences();
    }
    static bool ValidRecoveryId(string value) {return !String.IsNullOrEmpty(value)&&Regex.IsMatch(value,@"\A[A-Za-z0-9_-]{1,96}\z");}
    void LoadRecoveryRetries(Dictionary<string,RecoveryBackoff> saved) {
        if(saved==null)return;
        foreach(var entry in saved) {
            RecoveryBackoff state=entry.Value;
            if(recoveryRetries.Count>=MaximumRecoveryHistory)break;
            if(!ValidRecoveryId(entry.Key)||state==null||state.retriesStarted<0||state.retriesStarted>MaximumAutomaticRecoveryCycles||state.nextRetryUtcTicks<0||state.nextRetryUtcTicks>DateTime.MaxValue.Ticks)continue;
            recoveryRetries[entry.Key]=new RecoveryBackoff{retriesStarted=state.retriesStarted,nextRetryUtcTicks=state.nextRetryUtcTicks};
        }
    }
    bool PruneRecoveryRetries(IEnumerable<Row> persisted) {
        var retained=new HashSet<string>(StringComparer.Ordinal);foreach(Row row in persisted)if(row!=null&&ValidRecoveryId(row.id))retained.Add(row.id);
        var stale=new List<string>();foreach(string id in recoveryRetries.Keys)if(!retained.Contains(id))stale.Add(id);
        foreach(string id in stale)recoveryRetries.Remove(id);if(stale.Count>0)SavePreferences();return stale.Count>0;
    }
    void ForgetRecoveryRetry(string id) {if(!String.IsNullOrEmpty(id)&&recoveryRetries.Remove(id))SavePreferences();}
    void ScheduleRecoveryRetry(Row row) {
        if(row==null||!ValidRecoveryId(row.id))return;
        if(currentRoot!=null)try {PruneRecoveryRetries(Bridge.ReadRows(currentRoot));}catch(IOException) {}catch(UnauthorizedAccessException) {}
        RecoveryBackoff state;recoveryRetries.TryGetValue(row.id,out state);
        if(state==null) {if(recoveryRetries.Count>=MaximumRecoveryHistory)return;state=new RecoveryBackoff();}
        if(state.retriesStarted>=MaximumAutomaticRecoveryCycles) {state.nextRetryUtcTicks=0;recoveryRetries[row.id]=state;SavePreferences();return;}
        int delaySeconds=state.retriesStarted==0?30:120;state.nextRetryUtcTicks=DateTime.UtcNow.AddSeconds(delaySeconds).Ticks;recoveryRetries[row.id]=state;nextRecoveryScanUtc=DateTime.MinValue;SavePreferences();
    }
    bool RecoveryDelayElapsed(Row row,bool explicitResume) {
        RecoveryBackoff state;if(!recoveryRetries.TryGetValue(row.id,out state))return true;
        if(state.retriesStarted>=MaximumAutomaticRecoveryCycles)return false;
        if(explicitResume)return true;
        return state.nextRetryUtcTicks<=DateTime.UtcNow.Ticks;
    }
    void StartRecoveryAttempt(Row row) {
        if(row==null||!ValidRecoveryId(row.id))return;RecoveryBackoff state;
        if(!recoveryRetries.TryGetValue(row.id,out state)||state.nextRetryUtcTicks!=0||state.retriesStarted>=MaximumAutomaticRecoveryCycles)return;
        state.retriesStarted++;state.nextRetryUtcTicks=0;SavePreferences();
    }
    bool HasDueRecovery(DateTime nowUtc) {
        foreach(RecoveryBackoff state in recoveryRetries.Values)if(state!=null&&state.retriesStarted<MaximumAutomaticRecoveryCycles&&state.nextRetryUtcTicks>0&&state.nextRetryUtcTicks<=nowUtc.Ticks)return true;
        return false;
    }
    int RecoverPersistedRows(bool explicitResume,bool publish=true,bool automaticOnly=false) {
        if(currentRoot==null||closing||!capture.Checked||buffer.Count>=buffer.Capacity)return 0;
        List<Row> diskRows;List<Row> persisted;try {diskRows=Bridge.ReadRows(currentRoot);persisted=Bridge.UpsertRows(diskRows,rows);}catch(IOException) {return 0;}catch(UnauthorizedAccessException) {return 0;}
        var durableIds=new HashSet<string>(StringComparer.Ordinal);foreach(Row durable in diskRows)if(durable!=null&&ValidRecoveryId(durable.id))durableIds.Add(durable.id);
        PruneRecoveryRetries(diskRows);var originalStates=new Dictionary<string,string>(StringComparer.Ordinal);
        foreach(Row row in persisted)if(row!=null&&!String.IsNullOrEmpty(row.id))originalStates[row.id]=row.translationState;
        var activeId=activeAutomaticRow==null?null:activeAutomaticRow.id;
        int added=buffer.RecoverPersistedRows(persisted,delegate(Row row) {
            if(!durableIds.Contains(row.id))return false;
            if(String.Equals(row.id,activeId,StringComparison.Ordinal))return false;
            if(automaticOnly&&!recoveryRetries.ContainsKey(row.id))return false;
            return RecoveryDelayElapsed(row,explicitResume);
        },DateTime.UtcNow);
        if(added<=0) {nextRecoveryScanUtc=DateTime.UtcNow.AddSeconds(10);return 0;}
        var recoveredIds=new HashSet<string>(StringComparer.Ordinal);foreach(Row row in persisted)if(row!=null&&originalStates.ContainsKey(row.id)&&row.translationState=="pending"&&originalStates[row.id]!="pending")recoveredIds.Add(row.id);
        foreach(string id in recoveredIds) {
            RecoveryBackoff state;if(!recoveryRetries.TryGetValue(id,out state))state=new RecoveryBackoff();
            state.nextRetryUtcTicks=0;recoveryRetries[id]=state;
        }
        buffer.RemoveReadyRows(recoveredIds);
        rows.Clear();rows.AddRange(persisted);
        if(recoveredIds.Count>0)SavePreferences();nextRecoveryScanUtc=DateTime.UtcNow.AddSeconds(5);
        if(publish) {
            try {RecordRevision(PublishRows(currentRoot,rows,capture.Checked),false);}
            catch(IOException) {queueStatusPublishPending=true;}
            catch(UnauthorizedAccessException) {queueStatusPublishPending=true;}
        }
        return added;
    }
    static bool ValidHighlightColor(string value) {return value=="gold"||value=="cyan"||value=="pink"||value=="green";}
    string SelectedHighlightColor() {return highlightColor.SelectedIndex==1?"cyan":highlightColor.SelectedIndex==2?"pink":highlightColor.SelectedIndex==3?"green":"gold";}
    Dictionary<string,string> ReadPersonalGlossary() {
        if(personalGlossaryFile==null||!File.Exists(personalGlossaryFile))return new Dictionary<string,string>(StringComparer.OrdinalIgnoreCase);
        try {
            Bridge.Plain(Path.GetDirectoryName(personalGlossaryFile));if((File.GetAttributes(personalGlossaryFile)&FileAttributes.ReparsePoint)!=0||new FileInfo(personalGlossaryFile).Length>131072)throw new IOException("个人术语文件异常或超过 128 KB。");
            var loaded=new JavaScriptSerializer().Deserialize<Dictionary<string,string>>(File.ReadAllText(personalGlossaryFile));GameGlossary.SetPersonalTerms(loaded);return GameGlossary.GetPersonalTerms();
        } catch(Exception ex) {personalGlossaryLoadWarning="个人术语文件未能读取，原文件保留；请检查后再保存。";Say(ex.Message);return new Dictionary<string,string>(StringComparer.OrdinalIgnoreCase);}
    }
    void SaveLocalLanguageSettings() {
        try {
            Dictionary<string,string> terms=GameGlossary.ParsePersonalTerms(personalGlossaryEditor.Text);List<string> keywords=GameGlossary.ParseHighlightKeywords(highlightKeywordsEditor.Text);
            string normalizedKeywords=String.Join(Environment.NewLine,keywords.ToArray());string color=SelectedHighlightColor();
            string personalJson=new JavaScriptSerializer().Serialize(terms);
            if(System.Text.Encoding.UTF8.GetByteCount(personalJson)>131072)throw new ArgumentException("个人术语文件不能超过 128 KB，请减少词条或缩短译文后再保存。");
            if(personalGlossaryFile!=null) {Directory.CreateDirectory(Path.GetDirectoryName(personalGlossaryFile));Bridge.Atomic(personalGlossaryFile,personalJson);}
            GameGlossary.SetPersonalTerms(terms);highlightKeywordsEditor.Text=normalizedKeywords;initialHighlightKeywords=normalizedKeywords;initialHighlightEnabled=highlightEnabled.Checked;initialHighlightColor=color;
            long now=(long)(DateTime.UtcNow-new DateTime(1970,1,1)).TotalMilliseconds;highlightRevision=Math.Max(Math.Min(highlightRevision+1,MaximumChannelRevision-1),Math.Min(now,MaximumChannelRevision-1));SavePreferences();
            localLanguageStatus.Text="已保存到本机：个人术语 "+terms.Count+" 条，重点词 "+keywords.Count+" 个；内置词库 "+GameGlossary.EntryCount+" 条。";localLanguageStatus.ForeColor=Color.FromArgb(38,131,103);
            if(currentRoot!=null&&String.Equals(currentRoot,SelectedRoot,StringComparison.OrdinalIgnoreCase)) {
                try {RecordRevision(PublishRows(currentRoot,rows,capture.Checked),false);localLanguageStatus.Text+=" 游戏设置已同步。";}
                catch(Exception ex) {localLanguageStatus.Text+=" 游戏暂未同步，下次刷新会重试。";Say(ex.Message);}
            }
            Say("本机术语与重点词设置已保存。"+(personalGlossaryFile==null?"":" 个人词条不会进入插件或分发包。"));
        } catch(Exception ex) {localLanguageStatus.Text="未保存："+ex.Message;localLanguageStatus.ForeColor=Color.FromArgb(166,64,54);}
    }
    void SavePreferences() {if(initializing||preferencesFile==null)return;try {Directory.CreateDirectory(Path.GetDirectoryName(preferencesFile));var retryCopy=new Dictionary<string,RecoveryBackoff>(StringComparer.Ordinal);foreach(var entry in recoveryRetries)retryCopy[entry.Key]=new RecoveryBackoff{retriesStarted=entry.Value.retriesStarted,nextRetryUtcTicks=entry.Value.nextRetryUtcTicks};Bridge.Atomic(preferencesFile,new JavaScriptSerializer().Serialize(new UiPreferences {FontSize=12,ReadingFontSize=(int)fontSize.Value,ShowTimestamp=initialShowTimestamp,ShowChannel=initialShowChannel,ShowNickname=initialShowNickname,RefreshSeconds=(int)refreshSeconds.Value,SettingsRevision=settingsRevision,ChannelRevision=channelRevision,HighlightRevision=highlightRevision,HighlightEnabled=initialHighlightEnabled,HighlightKeywords=initialHighlightKeywords,HighlightColor=initialHighlightColor,Provider=Provider,GameLanguage=SelectedGameLanguage,QueueLimit=200,HistoryLimit=readerHistoryLimit,NotifySocial=readerNotifications.social,NotifyProgress=readerNotifications.progress,NotifyPartyLoot=readerNotifications.partyLoot,SoundWhisper=readerSoundWhisper,SoundKeywords=readerSoundKeywords,GameRoot=rememberedRoot,RecoveryRetries=retryCopy}));}catch(Exception ex) {Say("本机偏好未保存："+ex.Message);}}
    void Say(string text) {if(closing)return;if(status.TextLength>24000)status.Text=status.Text.Substring(status.TextLength-12000);status.AppendText(DateTime.Now.ToString("HH:mm:ss")+"  "+text+Environment.NewLine);}
    void SetBusy(bool value) {busy=value;choose.Enabled=scan.Enabled=candidates.Enabled=!value&&!discovering&&!capture.Checked;uninstall.Enabled=!value&&InstalledRoot!=null&&!capture.Checked;serviceTest.Enabled=!value&&!capture.Checked;UpdateDraftControls();key.Enabled=rememberKey.Enabled=providerChoice.Enabled=!value&&!capture.Checked;start.Enabled=capture.Checked||(!value&&!discovering);UpdateHome();}
    void AttachRoot(string selected) {
        ResetGameProviderSwitch();queuedCompose=activeCompose=null;composeStatus=null;composeStatusRoot=null;composePublishPending=false;ClearServiceStatus(false);
        string root=Bridge.Root(selected);bool legacy=Directory.Exists(Path.Combine(root,"data","Mods","Addons","ChatBridgeReturn"));Bridge.Install(root);migratedLegacy=legacy&&!Directory.Exists(Path.Combine(root,"data","Mods","Addons","ChatBridgeReturn"));var saved=Bridge.ReadRows(root);MarkPendingReaderRows(saved,"paused");
        if(!String.Equals(root,currentRoot,StringComparison.OrdinalIgnoreCase)) {lastPluginIssue=null;lastPluginIssueMs=-1;}
        AdvanceChannelRevision();gameReady=false;lastGameSeenUtc=DateTime.MinValue;buffer.ClearQueue();tail.Attach(Path.Combine(root,"Personal","Logs","mods.txt"));
        rows.Clear();rows.AddRange(saved);foreach(Row previous in saved)buffer.OrderSequence=Math.Max(buffer.OrderSequence,previous.order);
        currentRoot=rememberedRoot=root;gameReady=false;buffer.ClearQueue();translationCache.Clear();
        initializing=true;capture.Checked=true;initializing=false;ResetPublicationHistory();
        RecordRevision(PublishRows(root,rows,true),false);RecoverPersistedRows(true,false);
        RecordRevision(PublishRows(root,rows,true),false);SavePreferences();SetBusy(false);
        Say(migratedLegacy?"旧版已迁移并保留译文，请重启游戏后勾选 “巫师之怒聊天翻译”和“巫师之怒翻译同步”两个模块。":"安装已就绪，请在游戏内勾选 “巫师之怒聊天翻译”和“巫师之怒翻译同步”两个模块。");
    }
    void SelectRoot() {if(busy||capture.Checked)return;using(var dialog=new FolderBrowserDialog()) {dialog.Description="选择巫师之怒的游戏文件夹，里面应有 bin 和 data。";dialog.ShowNewFolderButton=false;if(SelectedRoot!=null)dialog.SelectedPath=SelectedRoot;if(dialog.ShowDialog(this)!=DialogResult.OK)return;string selected=GameDiscovery.NormalizeCandidate(dialog.SelectedPath);if(selected==null) {lastFailure="所选文件夹中没有找到游戏，请选择含 bin 和 data 的安装位置。";UpdateHome();return;}SetCandidates(new[]{selected});}}
    void OptionsChanged() {
        if(initializing||currentRoot==null)return;
        // A pause changes the capture epoch even when the file is locked.
        // Retire the previous receipts before attempting any new publication.
        gameReady=false;lastGameSeenUtc=DateTime.MinValue;ResetPublicationHistory();
        try {
            if(!capture.Checked) {buffer.ClearQueue();MarkPendingReaderRows("paused");}
            else {ClearServiceStatus(false);RecoverPersistedRows(true,false);}
            lastFailure=serviceStatus==null?null:serviceStatus.Message;
            RecordRevision(PublishRows(currentRoot,rows,capture.Checked),false);
            Say(capture.Checked?"已开始，等待游戏自动更新。":"已暂停在线翻译；游戏内正文记录在下次刷新后停止。");
        }catch(Exception ex) {ReportSettingsFailure(ex);}
        finally {SetBusy(busy);}
    }
    void Remove() {string root=InstalledRoot;if(root==null)return;if(MessageBox.Show(this,"请先在游戏内停用 LB_Allods_ChatBridge。卸载后会保留可恢复副本；从旧版迁移的安装可恢复原目录。继续？","卸载插件",MessageBoxButtons.YesNo,MessageBoxIcon.Question)!=DialogResult.Yes)return;try {Bridge.Remove(root);ResetGameProviderSwitch();initializing=true;capture.Checked=false;initializing=false;currentRoot=rememberedRoot=null;gameReady=false;buffer.ClearQueue();translationCache.Clear();SavePreferences();SetBusy(false);Say("插件已卸载，文件已保留在恢复副本中。");MessageBox.Show(this,"已卸载，原文件保留在游戏插件目录下的恢复副本中。","卸载完成",MessageBoxButtons.OK,MessageBoxIcon.Information);}catch(Exception ex) {lastFailure=ex.Message;Say(ex.Message);UpdateHome();}}
    void CancelRequest() {if(activeRequest!=null)try {activeRequest.Cancel();}catch(ObjectDisposedException) {}}
    async Task TestService() {
        if(busy||capture.Checked)return;
        if(!ProviderConfigured(Provider)) {lastFailure="先填写 DeepSeek 密钥，或切换免费翻译。";ShowServiceSettings();UpdateHome();return;}
        SetBusy(true);
        using(var request=new System.Threading.CancellationTokenSource()) {
            activeRequest=request;
            try {var watch=System.Diagnostics.Stopwatch.StartNew();string translated=await TranslationServices.Translate("Hello, traveler. Your adventure begins here.",Provider,key.Text.Trim(),request.Token);watch.Stop();if(closing)return;lastFailure=null;ClearServiceStatus(true);Say("所选翻译服务示例测试成功，用时 "+watch.Elapsed.TotalSeconds.ToString("0.0")+" 秒。");MessageBox.Show(this,TranslationServices.DisplayName(Provider)+"：本次示例用时 "+watch.Elapsed.TotalSeconds.ToString("0.0")+" 秒"+Environment.NewLine+translated+Environment.NewLine+"单次结果仅供参考，实际聊天可能需要排队。","翻译测试",MessageBoxButtons.OK,MessageBoxIcon.Information);}
            catch(OperationCanceledException) {}
            catch(Exception ex) {if(!closing) {ReportServiceFailure(ex,Provider,false);tabs.SelectedIndex=0;}}
            finally {if(Object.ReferenceEquals(activeRequest,request))activeRequest=null;if(!closing) {SyncProviderCooldown();SetBusy(false);}}
        }
    }
    void PublishDisplayRows() {
        if(currentRoot==null||closing||buffer.ReadyCount==0)return;
        if(!capture.Checked) {buffer.ClearQueue();return;}
        var ready=buffer.ReadyRows();var candidateRows=Bridge.UpsertRows(rows,ready);
        try {
            string revision=PublishRows(currentRoot,candidateRows,true);
            rows.Clear();rows.AddRange(candidateRows);buffer.CompleteReady(ready.Count);RecordRevision(revision,false);NotifyReaderRows(ready);
            foreach(Row published in ready) {
                if(published.translationState!="ready")continue;
                ForgetRecoveryRetry(published.id);
                buffer.Translated++;
                Say("译文已送到游戏，等待自动更新。");
            }
        }catch(IOException) {DisplayPublicationDelayed();}
        catch(UnauthorizedAccessException) {DisplayPublicationDelayed();}
    }
    void DisplayPublicationDelayed() {
        // Keep the untouched ready batch for a later publication attempt.
        if((DateTime.UtcNow-lastWarning).TotalSeconds>10) {Say("消息暂时无法写入游戏文件，正在重试同步。");lastWarning=DateTime.UtcNow;}
    }
    async Task Process(Row row) {
        if(row==null||closing)return;
        if(String.IsNullOrEmpty(row.id))row.id=Guid.NewGuid().ToString("N");
        if(ChatBuffer.IsOriginalOnly(row)) {if(row.automatic&&!capture.Checked) {buffer.Paused++;return;}buffer.RetainOriginal(row);PublishDisplayRows();return;}
        if(row.automatic&&!buffer.AcceptsChannel(row.channel)) {buffer.MarkChannelFiltered();return;}StartRecoveryAttempt(row);SetBusy(true);string root=currentRoot,provider=Provider,apiKey=key.Text.Trim();int epoch=captureEpoch;activeAutomaticRow=row.automatic?row:null;activeAutomaticStartedUtc=row.automatic?DateTime.UtcNow:DateTime.MinValue;if(row.automatic)PublishQueueStatusIfDue(true);bool remote=false,cacheHit=false;
        using(var request=new System.Threading.CancellationTokenSource()) {
            activeRequest=request;
            try {
                Say(ChatObjects.HasObjects(row)?"正在处理正文与装备链接…":"正在翻译外文…");
                await ChatObjects.Translate(row,async delegate(string input) {
                    request.Token.ThrowIfCancellationRequested();string exact,cached;
                    if(!ChatObjects.NeedsTranslation(input))return input;
                    if(GameGlossary.TryTranslateExact(input,out exact))return exact;
                    if(TryCachedTranslation(input,out cached)) {cacheHit=true;return cached;}
                    int wait;while((wait=(int)Math.Min(Int32.MaxValue-10,Math.Ceiling((TranslationServices.NextAvailableAt(provider)-DateTime.UtcNow).TotalMilliseconds)))>0)await Task.Delay(wait+10,request.Token);
                    remote=true;next=DateTime.UtcNow.AddSeconds(TranslationServices.MinimumIntervalSeconds(provider));
                    string translated=await TranslationServices.Translate(input,provider,apiKey,request.Token,translationCache);request.Token.ThrowIfCancellationRequested();
                    translationCache.Store(provider,input,translated);return translated;
                });
                request.Token.ThrowIfCancellationRequested();if(closing||root!=currentRoot)return;
                if(row.automatic&&!buffer.AcceptsChannel(row.channel)) {buffer.MarkChannelFiltered();return;}
                if(row.automatic&&(!capture.Checked||epoch!=captureEpoch)) {buffer.Paused++;return;}
                if(row.order<=0)row.order=++buffer.OrderSequence;
                if(remote)ClearServiceStatus(false);
                if(cacheHit)cacheHits++;
                lastFailure=serviceStatus==null?null:serviceStatus.Message;
                // The translation is complete. A file lock must retry only the
                // display transaction, without another request or provider error.
                buffer.MarkTranslationState(row,"ready");
                PublishDisplayRows();
            }catch(OperationCanceledException) {if(row.automatic&&capture.Checked&&epoch==captureEpoch&&!buffer.AcceptsChannel(row.channel))buffer.MarkChannelFiltered();}
            catch(Exception ex) {ProcessFailure(row,epoch,root,ex);}
            finally {
                if(Object.ReferenceEquals(activeRequest,request))activeRequest=null;
                if(Object.ReferenceEquals(activeAutomaticRow,row)) {activeAutomaticRow=null;activeAutomaticStartedUtc=DateTime.MinValue;}
                FinishTranslation();
                PublishQueueStatusIfDue();
            }
        }
    }
    async Task DraftToGame(bool fillGame=true,ComposeRequest origin=null) {
        if(busy||closing||pendingDraft!=null||draftCleanupRoot!=null)return;
        string input,language=origin==null?SelectedGameLanguage:origin.Language;
        try {input=ComposeRequest.ValidateInput(origin==null?draftInput.Text:origin.Input);}catch(IOException ex) {draftState.Text=ex.Message;return;}
        if(fillGame&&(currentRoot==null||InstalledRoot==null||!capture.Checked||!String.Equals(currentRoot,SelectedRoot,StringComparison.OrdinalIgnoreCase))) {draftState.Text="请先安装并开始翻译，或选择仅翻译预览。";return;}
        if(fillGame&&!gameReady) {draftState.Text="正在等待游戏连接，请确认插件和用户插件日志已开启。";return;}
        if(!ProviderConfigured(Provider)) {draftState.Text="请先填写 DeepSeek 密钥，或切换免费服务。";ShowServiceSettings();return;}
        string root=currentRoot,translationProvider=Provider;int epoch=captureEpoch;bool translatedReady=false;drafting=true;draftPreview.Clear();SetBusy(true);
        using(var request=new System.Threading.CancellationTokenSource()) {
            activeRequest=request;request.CancelAfter(120000);
            try {
                draftState.Text="正在翻译为"+GameLanguageName(language)+"…";if(origin!=null)SetComposeState(origin,"processing",draftState.Text);
                string translated=await (fixtureMode&&fixtureDraftTranslation!=null?fixtureDraftTranslation(input,language,request.Token):TranslationServices.TranslateToGame(input,translationProvider,key.Text.Trim(),language,request.Token));request.Token.ThrowIfCancellationRequested();
                if(closing||root!=currentRoot||epoch!=captureEpoch||(fillGame&&!capture.Checked))return;
                if(origin!=null) {ExpireGameConnection(DateTime.UtcNow);if(composeStatus==null||composeStatus.Id!=origin.Id||composeStatus.State!="processing")return;}
                previewLanguage=language;draftPreview.Text=TranslationServices.ValidateGameDraft(translated,language);translatedReady=true;
                if(Regex.IsMatch(input,@"[\p{L}]"))ClearServiceStatus(true);
                if(fillGame) {if(origin!=null)SetComposeState(origin,"ready","译文就绪：请打开原生聊天栏，随后自动填入。",false);QueueDraft(translated,language,origin==null?null:origin.Id);}
                else draftState.Text="译文已就绪，可复制，或连接游戏后填入。";
            }
            catch(OperationCanceledException) {if(!closing&&(origin==null||composeStatus!=null&&composeStatus.Id==origin.Id&&composeStatus.State!="cancelled")) {draftState.Text=origin==null&&queuedCompose!=null?"游戏内中文发言已排队，等待翻译服务…":"已取消或翻译超时，请重试。";if(origin!=null)SetComposeState(origin,"failed",draftState.Text);}}
            catch(Exception ex) {if(!closing&&(origin==null||composeStatus!=null&&composeStatus.Id==origin.Id&&composeStatus.State!="cancelled"))ReportDraftFailure(origin,ex,translationProvider,translatedReady);}
            finally {
                drafting=false;
                if(Object.ReferenceEquals(activeRequest,request))activeRequest=null;
                if(origin!=null&&Object.ReferenceEquals(activeCompose,origin))activeCompose=null;
                FinishTranslation();
            }
        }
    }
    void FinishTranslation() {
        if(closing)return;
        SyncProviderCooldown();
        SetBusy(false);
        ApplyPendingProviderSwitch();
        UpdateDiagnostics();
    }
    void ReportDraftFailure(ComposeRequest origin,Exception error,string provider,bool translatedReady) {
        string message=TranslationServices.ComposeFailureMessage(error,provider,translatedReady);
        if(!translatedReady)ReportServiceFailure(error,provider,true);
        draftState.Text=message;lastFailure=message;if(translatedReady)Say(message);
        if(origin!=null)SetComposeState(origin,"failed",message);
        var providerError=error as DeepSeekException;
        if(providerError!=null&&providerError.Status==429)next=DateTime.UtcNow.AddSeconds(Math.Max(30,TranslationServices.MinimumIntervalSeconds(provider)));
    }
    bool TryCachedTranslation(string input,out string result) {
        result=null;if(!ProviderConfigured(Provider))return false;
        return translationCache.TryGet(Provider,input,out result)||Provider==TranslationServices.MyMemoryProvider&&TranslationServices.TryCachedMyMemory(input,translationCache,out result);
    }
    void SyncProviderCooldown() {DateTime allowed=TranslationServices.NextAvailableAt(Provider);if(allowed>next)next=allowed;}
    bool CanPublishAutomatic(int epoch,int channel) {return capture.Checked&&epoch==captureEpoch&&buffer.AcceptsChannel(channel);}
    void ProcessFailure(Row row,int epoch,string root,Exception ex) {
        if(closing||root!=currentRoot)return;if(row.automatic&&(!capture.Checked||epoch!=captureEpoch)) {buffer.Paused++;return;}
        if(ChatBuffer.IsOriginalOnly(row)) {buffer.RetainOriginal(row);PublishDisplayRows();return;}
        if(row.automatic&&!buffer.AcceptsChannel(row.channel)) {buffer.MarkChannelFiltered();return;}
        var provider=ex as DeepSeekException;bool blocked=PausesService(ex,Provider);
        if(blocked&&row.automatic)buffer.MarkTranslationState(row,"failed");
        ReportServiceFailure(ex,Provider,true);if(blocked) {PreserveFailedOriginal(row);if(row.automatic)ScheduleRecoveryRetry(row);return;}
        if(provider!=null&&provider.Status==429)next=DateTime.UtcNow.AddSeconds(Math.Max(30,TranslationServices.MinimumIntervalSeconds(Provider)));
        if(row.automatic) {
            buffer.Retry(row);
            if(row.translationState=="failed"||row.translationState=="dropped") {PreserveFailedOriginal(row);ScheduleRecoveryRetry(row);}
        }
    }
    // Pausing capture invalidates work still waiting to apply. Keep an already
    // completed provider receipt until the game can read it, even if the new
    // service immediately pauses capture on an authentication/balance error.
    void ResetPublicationHistory() {
        pendingGameProviderSwitch=null;ClearGameClockSample();ResetReaderClipboardHeartbeat();InvalidateCaptureSession();
        activeRevisions.Clear();revisionOrder.Clear();publicationTimes.Clear();
        lastAcknowledgedPublicationMs=-1;deliveryTransitMs=0;confirmedRevision=publishedRevision=null;
    }
    void RecordRevision(string revision,bool reset) {
        if(reset)ResetPublicationHistory();
        publishedRevision=revision;if(activeRevisions.Add(revision)) {revisionOrder.Enqueue(revision);publicationTimes[revision]=DeliveryNowMs;}
        if(revisionOrder.Count>128){string old=revisionOrder.Dequeue();activeRevisions.Remove(old);publicationTimes.Remove(old);}
    }
    long DeliveryWindowMs {get {return 1000L*Math.Max(15,(int)refreshSeconds.Value+10);}}
    void AcknowledgePublication(string revision) {
        long sent;
        if(revision==null||!publicationTimes.TryGetValue(revision,out sent)||sent<=lastAcknowledgedPublicationMs)return;
        // Only the first receipt of a newer, still-current snapshot measures
        // transfer time. Never credit replays or more than one Feed retry.
        long transit=DeliveryNowMs-sent;
        deliveryTransitMs=transit>0&&transit<=DeliveryWindowMs?Math.Min(5000L,transit):0;
        lastAcknowledgedPublicationMs=sent;
    }
    bool DeliveryFresh(bool includeTransit=true) {
        long age=DeliveryNowMs-lastAcknowledgedPublicationMs;
        return lastAcknowledgedPublicationMs>=0&&age>=0&&age<=DeliveryWindowMs+(includeTransit?deliveryTransitMs:0);
    }
    bool IsSynchronized(DateTime now) {return !publicationWriteFailed&&HasGameConnection(currentRoot,capture.Checked,now)&&DeliveryFresh();}
    bool IsActiveRevision(string revision) {return !String.IsNullOrEmpty(revision)&&(activeRevisions.Contains(revision)||String.Equals(confirmedRevision,revision,StringComparison.Ordinal));}
    void ResetGameProviderSwitch() {pendingGameProviderSwitch=null;gameProviderAckRevision=gameProviderAckRequestId=null;providerRequestsSeen.Clear();providerRequestOrder.Clear();}
    void ObserveProviderRequest(string line) {
        ProviderSwitchRequest request;if(currentRoot==null||closing||!ProviderSwitchRequest.TryRead(line,out request)||!IsActiveRevision(request.Revision))return;
        if(request.RequestId==null) {
            if(String.Equals(gameProviderAckRevision,request.Revision,StringComparison.Ordinal)||pendingGameProviderSwitch!=null)return;
        } else {
            if(!providerRequestsSeen.Add(request.RequestId))return;
            providerRequestOrder.Enqueue(request.RequestId);if(providerRequestOrder.Count>512)providerRequestsSeen.Remove(providerRequestOrder.Dequeue());
        }
        // Latest explicit modern intent supersedes only queued control work.
        // The service of an in-flight translation changes at the idle boundary.
        pendingGameProviderSwitch=new PendingProviderSwitch {Root=currentRoot,Revision=request.Revision,Provider=request.Provider,RequestId=request.RequestId,Epoch=captureEpoch};
    }
    bool IsCurrentProviderRequest(PendingProviderSwitch request) {
        return request!=null&&!closing&&currentRoot!=null&&request.Epoch==captureEpoch&&String.Equals(request.Root,currentRoot,StringComparison.OrdinalIgnoreCase);
    }
    bool ProviderConfigured(string provider) {
        return !TranslationServices.RequiresKey(provider)||DeepSeekSettings.ValidKey(key.Text.Trim());
    }
    void ApplyPendingProviderSwitch() {
        PendingProviderSwitch request=pendingGameProviderSwitch;
        if(request==null)return;
        if(!IsCurrentProviderRequest(request)) {pendingGameProviderSwitch=null;return;}
        if(busy)return;
        pendingGameProviderSwitch=null;gameProviderAckRevision=request.Revision;gameProviderAckRequestId=request.RequestId;
        if(!ProviderConfigured(request.Provider)) {
            string message="游戏内切换到 DeepSeek 失败：请先在助手的翻译服务设置中填写密钥。";
            serviceStatus=new ServiceStatus {State="warning",Message=message};serviceStatusRoot=currentRoot;lastFailure=message;servicePublishPending=true;Say(message);UpdateHome();return;
        }
        if(request.Provider!=Provider)SelectProvider(request.Provider);
        // Keep the acknowledgement in memory until an atomic publication
        // succeeds; a transient write failure must not lose the actual choice.
        servicePublishPending=true;
    }
    void RetireCaptureSession(string session) {
        if(session!=null&&retiredCaptureSessions.Add(session)) {retiredCaptureSessionOrder.Enqueue(session);if(retiredCaptureSessionOrder.Count>128)retiredCaptureSessions.Remove(retiredCaptureSessionOrder.Dequeue());}
    }
    void InvalidateCaptureSession() {
        // The capture VM outlives publications and pause/resume. Preserve only a
        // same-root candidate; a fresh run-bound SESSION receipt must rebind it.
        if(activeCaptureSession!=null&&!String.Equals(activeCaptureRoot,currentRoot,StringComparison.OrdinalIgnoreCase)) {RetireCaptureSession(activeCaptureSession);activeCaptureSession=activeCaptureRoot=null;}
        activeCaptureEpoch=-1;
    }
    void ObserveCaptureSession(string line,DateTime receivedUtc) {
        if(currentRoot==null||!capture.Checked||closing)return;
        var binding=Regex.Match(line,@"CBRETURN\|SESSION\|(?<revision>[A-Za-z0-9]{1,80})\|(?<session>[A-Za-z0-9]{1,48}-[1-9][0-9]{0,8})[ \t\r]*$");
        bool periodic=binding.Success;
        if(!periodic)binding=Regex.Match(line,@"CBRETURN\|CAPTURE_READY\|(?<session>[A-Za-z0-9]{1,48}-[1-9][0-9]{0,8})[ \t\r]*$");
        if(!binding.Success)return;
        string session=binding.Groups["session"].Value;int separator=session.LastIndexOf('-'),generation;
        if(separator<1||!Int32.TryParse(session.Substring(separator+1),out generation)||generation>100000000)return;
        string revision=periodic?binding.Groups["revision"].Value:session.Substring(0,separator);
        if(!IsActiveRevision(revision)||retiredCaptureSessions.Contains(session))return;
        if(activeCaptureSession!=null&&session!=activeCaptureSession) {RetireCaptureSession(activeCaptureSession);ClearGameClockSample();ClearDisconnectedCompose("游戏会话已重启，已取消等待；请重新点击翻译。");}
        activeCaptureSession=session;activeCaptureRoot=currentRoot;activeCaptureEpoch=captureEpoch;
        confirmedRevision=revision;AcknowledgePublication(confirmedRevision);gameReady=true;lastGameSeenUtc=receivedUtc;
    }
    bool CaptureBelongsToCurrentRun(CaptureEvent item) {
        if(item.Id==null||!capture.Checked||closing||activeCaptureEpoch!=captureEpoch||!String.Equals(activeCaptureRoot,currentRoot,StringComparison.OrdinalIgnoreCase))return false;
        var session=Regex.Match(item.Id,@"\A([A-Za-z0-9]{1,48}-[1-9][0-9]{0,8}):[0-9]{1,12}\z");
        return session.Success&&String.Equals(activeCaptureSession,session.Groups[1].Value,StringComparison.Ordinal);
    }
    const string LogReadWarning="暂未读到游戏日志，请检查用户插件日志是否开启。";
    const string BackgroundWarning="后台同步遇到暂时错误，助手会自动重试。";
    int DeliveryAgeSeconds(long timestamp) {
        long elapsed=DeliveryNowMs-timestamp;
        return timestamp<0||elapsed<0?-1:RuntimeDiagnostics.Seconds(TimeSpan.FromMilliseconds(elapsed));
    }
    string RecentFeedIssue() {
        if(lastPluginIssue==null||lastPluginIssueMs<lastAcknowledgedPublicationMs)return null;
        if(!lastPluginIssue.StartsWith("REFRESH_",StringComparison.Ordinal)&&!lastPluginIssue.StartsWith("FEED_",StringComparison.Ordinal))return null;
        int age=DeliveryAgeSeconds(lastPluginIssueMs);
        return age>=0&&age<=30?RuntimeDiagnostics.PluginMessage(lastPluginIssue):null;
    }
    void ObservePluginIssue(string code) {
        if(code==null)return;
        if(code=="REFRESH_RETRY") {
            feedRetries++;
            // Keep a specific send/prepare failure when its missing commit
            // subsequently triggers the generic watchdog timeout.
            if(lastPluginIssue!=null&&lastPluginIssue.StartsWith("FEED_",StringComparison.Ordinal)&&DeliveryNowMs-lastPluginIssueMs<=10000)return;
        }
        lastPluginIssue=code;lastPluginIssueMs=DeliveryNowMs;
        if((DateTime.UtcNow-lastWarning).TotalSeconds>10) {Say(RuntimeDiagnostics.PluginMessage(code));lastWarning=DateTime.UtcNow;}
    }
    void ReportLogReadFailure(Exception error) {if((DateTime.UtcNow-lastWarning).TotalSeconds>10) {lastFailure=LogReadWarning;Say(lastFailure+error.Message);lastWarning=DateTime.UtcNow;}}
    void ReadGameLog() {
        ExpireGameConnection(DateTime.UtcNow);reading=true;
        try {foreach(string line in tail.Read()) {
            int marker=line.IndexOf("CBRETURN|",StringComparison.Ordinal);
            if(marker<0)continue;
            ObserveReaderClipboardHeartbeat(line,DateTime.UtcNow);ObserveReaderClipboard(line);ObserveDraftReceipt(line);ObserveCompose(line);ObserveProviderRequest(line);ObserveCaptureSession(line,DateTime.UtcNow);
            CaptureEvent item;if(CaptureProtocol.TryRead(line,out item)) {
                if(CaptureBelongsToCurrentRun(item)) {bool newChannel=!buffer.Channels.ContainsKey(item.Channel);buffer.Observe(item,capture.Checked);if(newChannel&&buffer.Channels.ContainsKey(item.Channel))PublishChannelState(true);}
                continue;
            }
            ObserveGameHeartbeat(line,DateTime.UtcNow);
            ObservePluginIssue(RuntimeDiagnostics.PluginIssue(line,marker));
        }if(lastFailure==LogReadWarning)lastFailure=serviceStatus==null?null:serviceStatus.Message;}
        catch(IOException ex) {ReportLogReadFailure(ex);}catch(UnauthorizedAccessException ex) {ReportLogReadFailure(ex);}
        finally {reading=false;ExpireGameConnection(DateTime.UtcNow);}
    }
    async Task Tick() {
        if(currentRoot==null||reading||closing)return;
        ReadGameLog();
        PublishReaderClipboardReceipt();
        ApplyPendingProviderSwitch();
        PublishDisplayRows();
        ExpireDraft();RetryDraftCleanup();if(channelStatePublishPending)PublishChannelState();if(composePublishPending)PublishCompose();if(servicePublishPending)PublishService();
        DateTime recoveryNow=DateTime.UtcNow;if(!busy&&capture.Checked&&buffer.Count<buffer.Capacity&&recoveryNow>=nextRecoveryScanUtc&&HasDueRecovery(recoveryNow))RecoverPersistedRows(false,true,true);
        if(queuedCompose!=null) {
            ComposeRequest compose=queuedCompose;
            if(!capture.Checked||compose.Root!=currentRoot||compose.Epoch!=captureEpoch) {CancelCompose("游戏连接已切换，请重新点击翻译。");PublishCompose();}
            else if((DateTime.UtcNow-compose.ReceivedUtc).TotalSeconds>=120) {queuedCompose=null;SetComposeState(compose,"failed","等待翻译超时，请重试或切换服务。");UpdateDraftControls();}
            else if(!busy&&DateTime.UtcNow>=next&&pendingDraft==null&&draftCleanupRoot==null&&gameReady) {
                queuedCompose=null;activeCompose=compose;await DraftToGame(true,compose);
                if(Object.ReferenceEquals(activeCompose,compose)) {activeCompose=null;SetComposeState(compose,"failed",draftState.Text);UpdateDraftControls();}
            }
        }
        if(!busy&&queuedCompose==null&&activeCompose==null&&capture.Checked&&buffer.Count>0) {Row queued=DateTime.UtcNow>=next?buffer.Take():buffer.TakeMatching(delegate(Row candidate) {string exact;return ChatObjects.CanCompleteLocally(candidate,delegate(string prose) {return GameGlossary.TryTranslateExact(prose,out exact)||TryCachedTranslation(prose,out exact);});});if(queued!=null)await Process(queued);}
        PublishQueueStatusIfDue();
        // Reflect this tick's final write result, including a successful retry.
        if(lastFailure==BackgroundWarning&&!publicationWriteFailed)lastFailure=serviceStatus==null?null:serviceStatus.Message;
        if(!closing&&!IsDisposed)UpdateDiagnostics();
    }
    DiagnosticsSnapshot DiagnosticSnapshot() {
        DateTime now=DateTime.UtcNow;
        return new DiagnosticsSnapshot {Provider=Provider,GameSelected=SelectedRoot!=null,Attached=currentRoot!=null,
            CaptureEnabled=capture.Checked,Connected=IsSynchronized(now),Busy=busy,
            UptimeSeconds=RuntimeDiagnostics.Seconds(uptime.Elapsed),
            HeartbeatAgeSeconds=lastGameSeenUtc==DateTime.MinValue?-1:RuntimeDiagnostics.Seconds(now-lastGameSeenUtc),
            ConfirmedSnapshotAgeSeconds=DeliveryAgeSeconds(lastAcknowledgedPublicationMs),
            GameClockAgeSeconds=gameClockSampleReceivedUtc==DateTime.MinValue?-1:RuntimeDiagnostics.Seconds(now-gameClockSampleReceivedUtc),
            PublicationWriteFailed=publicationWriteFailed,FeedRetries=feedRetries,
            LastPluginIssue=lastPluginIssue,LastPluginIssueAgeSeconds=DeliveryAgeSeconds(lastPluginIssueMs),
            LastServiceProvider=lastServiceProvider,LastServiceFailure=lastServiceFailure,LastServiceHttpStatus=lastServiceHttpStatus,
            LastServiceFailureAgeSeconds=DeliveryAgeSeconds(lastServiceFailureMs),
            RetryAfterSeconds=RuntimeDiagnostics.Seconds(next-now),RefreshSeconds=(int)refreshSeconds.Value,
            QueueDepth=buffer.Count,QueueLimit=buffer.Capacity,Received=buffer.Received,Translated=buffer.Translated,
            Retries=buffer.Retries,Failed=buffer.Failed,Dropped=buffer.Dropped,ChineseSkipped=buffer.ChineseSkipped,
            CacheEntries=translationCache.Count,CacheHits=cacheHits,
            ServiceState=serviceStatus==null?null:serviceStatus.State,ComposeState=composeStatus==null?null:composeStatus.State};
    }
    string ChooseDiagnosticsPath() {
        using(var dialog=new SaveFileDialog {Title="导出脱敏诊断",Filter="诊断 JSON (*.json)|*.json",DefaultExt="json",
            AddExtension=true,OverwritePrompt=true,RestoreDirectory=true,
            FileName="LB_Allods_ChatBridge-diagnostics-"+DateTime.Now.ToString("yyyyMMdd-HHmmss")+".json"})
            return dialog.ShowDialog(this)==DialogResult.OK?dialog.FileName:null;
    }
    void ExportDiagnostics() {
        if(closing)return;
        try {
            string path=diagnosticsSavePath();if(String.IsNullOrEmpty(path))return;
            RuntimeDiagnostics.WriteReport(path,DiagnosticSnapshot());
            diagnosticSummary.Text="已导出脱敏诊断，仅含状态与计数；请检查后再分享。";
        }catch(Exception) {diagnosticSummary.Text="导出失败，请选择可写的 JSON 位置；原文件未被替换。";}
        ReflowReading();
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
    void ServiceFailureFixture(string root,string file) {
        const string privateError="PRIVATE_SERVICE_ERROR https://private.invalid/?key=sk-private-fixture PRIVATE_CHAT_FIXTURE";
        string previousProvider=Provider,previousKey=key.Text;
        foreach(int code in new[]{401,402}) {
            capture.Checked=false;SelectProvider(TranslationServices.DeepSeekProvider);capture.Checked=true;
            int epoch=captureEpoch;var error=new DeepSeekException(code,privateError);
            ProcessFailure(new Row {automatic=true,channel=-2,original="Please translate this service failure fixture sentence."},epoch,root,error);SetBusy(false);
            string expected=TranslationServices.ComposeFailureMessage(error,TranslationServices.DeepSeekProvider),payload=File.ReadAllText(file);
            if(capture.Checked||!key.Enabled||lastFailure!=expected||serviceStatus==null||serviceStatus.State!="error"||!payload.Contains("capture=false")||!payload.Contains("serviceState=\"error\"")||!payload.Contains("serviceMessageGbk=\""+Bridge.Hex(expected)+"\""))throw new Exception("Credential/balance failure was lost while pausing capture");
            if(!homeState.Text.Contains("翻译已暂停")||homeState.Text.Contains("已连接")||homeState.ForeColor!=Color.FromArgb(142,84,17)||homeServiceAlert.ForeColor!=Color.FromArgb(142,84,17)||!homeServiceAlert.Text.Contains("翻译服务提醒"))throw new Exception("Paused provider rejection looks like a broken or confirmed helper connection");
            PublishReading();ProcessFailure(new Row {automatic=true,channel=-2,original="Please translate this service failure fixture sentence."},epoch,root,new Exception("STALE_SERVICE_FAILURE"));
            if(lastFailure!=expected||!File.ReadAllText(file).Contains(Bridge.Hex(expected)))throw new Exception("Paused/stale request replaced persistent service cause");
            if(payload.Contains(privateError)||payload.Contains(Bridge.Hex(privateError))||status.Text.Contains("PRIVATE_SERVICE_ERROR"))throw new Exception("Private service exception leaked");
            key.Text=previousKey+"x";
            if(serviceStatus!=null||File.ReadAllText(file).Contains("serviceState="))throw new Exception("Changing key did not clear stale service error");
            key.Text=previousKey;
        }
        SelectProvider(TranslationServices.MyMemoryProvider);capture.Checked=true;
        ProcessFailure(new Row {automatic=true,channel=-2,original="Please translate this service failure fixture sentence."},captureEpoch,root,new DeepSeekException(429,privateError,TranslationFailureKind.QuotaExhausted));
        if(capture.Checked||serviceStatus==null||!serviceStatus.Message.Contains("今日免费额度已用完")||!File.ReadAllText(file).Contains("serviceState=\"error\""))throw new Exception("Confirmed daily quota did not pause with a visible cause");
        SelectProvider(TranslationServices.GoogleProvider);
        if(serviceStatus!=null||File.ReadAllText(file).Contains("serviceState="))throw new Exception("Switching provider retained old quota failure");
        capture.Checked=true;ProcessFailure(new Row {automatic=true,channel=-2,original="Please translate this service failure fixture sentence."},captureEpoch,root,new DeepSeekException(429,privateError,TranslationFailureKind.QuotaOrRateLimited));
        if(!capture.Checked||serviceStatus==null||serviceStatus.State!="warning"||serviceStatus.Message.Contains("今日")||(next-DateTime.UtcNow).TotalSeconds<25)throw new Exception("Temporary limit was treated as a daily quota or not backed off");
        ObserveGameHeartbeat("CBRETURN|HEARTBEAT|"+publishedRevision+"|1",DateTime.UtcNow);UpdateHome();if(homeState.Text!="助手已连接 · 翻译服务需处理"||homeState.ForeColor!=Color.FromArgb(142,84,17)||!serviceStatus.Message.Contains("更换服务商"))throw new Exception("Connected helper lost the separate rate-limit guidance");
        buffer.ClearQueue();Process(new Row {original="DPS",channel=-2,automatic=true}).GetAwaiter().GetResult();
        if(serviceStatus==null||lastFailure!=serviceStatus.Message||!File.ReadAllText(file).Contains("serviceState="))throw new Exception("Local glossary result falsely cleared remote service failure");
        capture.Checked=false;SelectProvider(TranslationServices.DeepSeekProvider);capture.Checked=true;
        string saved=file+".service-fixture";File.Move(file,saved);Directory.CreateDirectory(file);
        try {ProcessFailure(new Row {automatic=true,channel=-2,original="Please translate this service failure fixture sentence."},captureEpoch,root,new DeepSeekException(402,privateError));if(!servicePublishPending||serviceStatus==null)throw new Exception("Failed service publication was forgotten");}
        finally {Directory.Delete(file);File.Move(saved,file);}
        PublishService();if(servicePublishPending||!File.ReadAllText(file).Contains("serviceMessageGbk=\""+Bridge.Hex(serviceStatus.Message)+"\""))throw new Exception("Service publication retry lost paused error");
        string valid=File.ReadAllText(file);
        foreach(var invalid in new[]{new ServiceStatus {State="bad\"",Message="状态"},new ServiceStatus {State="error",Message=new string('中',251)},new ServiceStatus {State="warning",Message="第一行\n第二行"}}) {
            bool rejected=false;try {Bridge.Publish(root,rows,false,true,3,22,0,null,null,invalid);}catch(IOException) {rejected=true;}
            if(!rejected||File.ReadAllText(file)!=valid)throw new Exception("Invalid service state replaced valid game data");
        }
        capture.Checked=true;
        if(serviceStatus!=null||File.ReadAllText(file).Contains("serviceState="))throw new Exception("Resume did not clear stale service failure");
        capture.Checked=false;SelectProvider(previousProvider);key.Text=previousKey;next=DateTime.MinValue;buffer.ClearQueue();SetBusy(false);
        Console.WriteLine("PASS: game service 401/402/daily quota cause survives pause/publication retries, transient backoff, key/provider/resume clear, bounded safe protocol and private error redaction; no network");
    }
    void GameProviderSwitchFixture(string root,string log,string file) {
        if(busy||activeRequest!=null||pendingGameProviderSwitch!=null)throw new InvalidOperationException("Provider fixture requires an idle helper.");
        string previousProvider=Provider,previousKey=key.Text,previousAck=gameProviderAckRevision,previousAckId=gameProviderAckRequestId,previousFailure=lastFailure,previousServiceRoot=serviceStatusRoot;
        ServiceStatus previousService=serviceStatus;DateTime previousNext=next;bool previousCapture=capture.Checked;
        try {
            buffer.ClearQueue();capture.Checked=false;key.Text="";SelectProvider(TranslationServices.MyMemoryProvider);ClearServiceStatus(false);capture.Checked=true;
            string busyRevision=publishedRevision,ackBefore=gameProviderAckRevision;
            using(var inflight=new System.Threading.CancellationTokenSource()) {
                activeRequest=inflight;SetBusy(true);
                try {
                    File.AppendAllText(log,"CBRETURN|PROVIDER|"+busyRevision+"|google\n");Tick().GetAwaiter().GetResult();
                    if(Provider!=TranslationServices.MyMemoryProvider||gameProviderAckRevision!=ackBefore||pendingGameProviderSwitch==null||inflight.IsCancellationRequested)throw new InvalidOperationException("Busy provider request changed or acknowledged the in-flight service.");
                    File.AppendAllText(log,"CBRETURN|PROVIDER|"+busyRevision+"|google\n");Tick().GetAwaiter().GetResult();
                    if(Provider!=TranslationServices.MyMemoryProvider||gameProviderAckRevision!=ackBefore||inflight.IsCancellationRequested)throw new InvalidOperationException("Duplicate busy provider request changed the active request.");
                    ReportServiceFailure(new DeepSeekException(429,"OFFLINE QUOTA FIXTURE",TranslationFailureKind.QuotaExhausted),Provider,true);
                    if(!capture.Checked||pendingGameProviderSwitch==null||inflight.IsCancellationRequested||Provider!=TranslationServices.MyMemoryProvider)
                        throw new InvalidOperationException("The outgoing provider's quota failure cancelled a pending game switch.");
                    activeRequest=null;FinishTranslation();Tick().GetAwaiter().GetResult();
                    string payload=File.ReadAllText(file);
                    if(!capture.Checked||serviceStatus!=null||!payload.Contains("capture=true")||payload.Contains("serviceState="))
                        throw new InvalidOperationException("A completed explicit switch inherited the previous provider's pause or error.");
                    if(Provider!=TranslationServices.GoogleProvider||gameProviderAckRevision!=busyRevision||pendingGameProviderSwitch!=null||!payload.Contains("provider=\"google\"")||!payload.Contains("providerAckRevision=\""+busyRevision+"\""))throw new InvalidOperationException("Idle boundary did not apply and publish the queued service.");
                }finally {if(Object.ReferenceEquals(activeRequest,inflight))activeRequest=null;SetBusy(false);}
            }
            capture.Checked=false;string pausedRevision=publishedRevision;
            File.AppendAllText(log,"CBRETURN|PROVIDER|"+pausedRevision+"|mymemory\n");Tick().GetAwaiter().GetResult();
            if(capture.Checked||Provider!=TranslationServices.MyMemoryProvider||gameProviderAckRevision!=pausedRevision||pendingGameProviderSwitch!=null)throw new InvalidOperationException("Paused helper did not accept a game provider switch.");
            string missingKeyRevision=publishedRevision;
            File.AppendAllText(log,"CBRETURN|PROVIDER|"+missingKeyRevision+"|deepseek\n");Tick().GetAwaiter().GetResult();
            string rejected=File.ReadAllText(file);
            if(capture.Checked||Provider!=TranslationServices.MyMemoryProvider||gameProviderAckRevision!=missingKeyRevision||serviceStatus==null||serviceStatus.State!="warning"||!serviceStatus.Message.Contains("DeepSeek")||!rejected.Contains("provider=\"mymemory\"")||!rejected.Contains("providerAckRevision=\""+missingKeyRevision+"\""))throw new InvalidOperationException("Missing DeepSeek key did not acknowledge rejection with the actual provider.");
            // Model a configured key whose service rejects authentication or
            // balance immediately after the switch, before the game's reload.
            key.Text="sk-offline-provider-fixture-not-a-real-key";capture.Checked=true;
            string failedServiceRevision=publishedRevision;
            File.AppendAllText(log,"CBRETURN|PROVIDER|"+failedServiceRevision+"|deepseek\n");Tick().GetAwaiter().GetResult();
            if(Provider!=TranslationServices.DeepSeekProvider||gameProviderAckRevision!=failedServiceRevision)throw new InvalidOperationException("Configured DeepSeek was not acknowledged before the service failure fixture.");
            ProcessFailure(new Row {automatic=true,channel=-2,original="Please translate this provider receipt fixture sentence."},captureEpoch,root,new DeepSeekException(402,"OFFLINE PROVIDER RECEIPT FIXTURE"));
            Tick().GetAwaiter().GetResult();string failedService=File.ReadAllText(file);
            if(capture.Checked||gameProviderAckRevision!=failedServiceRevision||!failedService.Contains("provider=\"deepseek\"")||!failedService.Contains("providerAckRevision=\""+failedServiceRevision+"\""))throw new InvalidOperationException("An immediate DeepSeek failure erased the completed provider receipt.");
            string wrapRevision=publishedRevision;
            File.AppendAllText(log,"CBRETURN|PROVIDER|"+wrapRevision+"|mymemory\n");Tick().GetAwaiter().GetResult();
            if(Provider!=TranslationServices.MyMemoryProvider||gameProviderAckRevision!=wrapRevision||pendingGameProviderSwitch!=null)throw new InvalidOperationException("Provider selection could not wrap from failed DeepSeek while paused.");
            key.Text="";
            string retryRevision=publishedRevision,saved=file+".provider-fixture";File.Move(file,saved);Directory.CreateDirectory(file);
            try {
                File.AppendAllText(log,"CBRETURN|PROVIDER|"+retryRevision+"|google\n");Tick().GetAwaiter().GetResult();
                if(Provider!=TranslationServices.GoogleProvider||gameProviderAckRevision!=retryRevision||!servicePublishPending)throw new InvalidOperationException("Transient publication failure lost the applied service acknowledgement.");
            }finally {Directory.Delete(file);File.Move(saved,file);}
            Tick().GetAwaiter().GetResult();string retried=File.ReadAllText(file);
            if(servicePublishPending||!retried.Contains("provider=\"google\"")||!retried.Contains("providerAckRevision=\""+retryRevision+"\""))throw new InvalidOperationException("Applied service acknowledgement was not retried atomically.");
            string currentRevision=publishedRevision,currentAck=gameProviderAckRevision;
            ObserveProviderRequest("CBRETURN|PROVIDER|staleProviderFixture|mymemory");ObserveProviderRequest("CBRETURN|PROVIDER|"+currentRevision+"|unknown");
            if(pendingGameProviderSwitch!=null||gameProviderAckRevision!=currentAck)throw new InvalidOperationException("Invalid provider request changed the confirmed choice.");
            SetBusy(true);ObserveProviderRequest("CBRETURN|PROVIDER|"+currentRevision+"|mymemory");
            if(pendingGameProviderSwitch==null)throw new InvalidOperationException("Valid busy provider request was not retained.");
            capture.Checked=true;
            if(pendingGameProviderSwitch!=null||gameProviderAckRevision!=currentAck)throw new InvalidOperationException("Capture epoch reset retained unapplied work or erased a completed provider receipt.");
            buffer.ClearQueue();SetBusy(false);Tick().GetAwaiter().GetResult();
            if(Provider!=TranslationServices.GoogleProvider)throw new InvalidOperationException("Invalidated provider request applied in a later session.");
            Console.WriteLine("PASS: game provider switches defer during busy work, acknowledge actual provider only when idle, work paused, reject missing keys, retain receipts across immediate service failure, retry publication and discard invalid/session-stale requests; no network");
        } finally {
            activeRequest=null;SetBusy(false);buffer.ClearQueue();capture.Checked=false;key.Text=previousKey;SelectProvider(previousProvider);capture.Checked=previousCapture;ResetGameProviderSwitch();gameProviderAckRevision=previousAck;gameProviderAckRequestId=previousAckId;next=previousNext;
            serviceStatus=previousService;serviceStatusRoot=previousServiceRoot;lastFailure=previousFailure;RecordRevision(PublishRows(root,rows,capture.Checked),false);UpdateHome();
        }
    }
    public void RunProviderSwitchTests() {
        string root=Path.Combine(Path.GetTempPath(),"lb-provider-identity-"+Guid.NewGuid().ToString("N"));
        Action<bool,string> check=delegate(bool ok,string message) {if(!ok)throw new InvalidOperationException("Provider identity fixture: "+message);};
        try {
            Directory.CreateDirectory(Path.Combine(root,"bin"));Directory.CreateDirectory(Path.Combine(root,"data"));Directory.CreateDirectory(Path.Combine(root,"Personal","Logs"));
            File.WriteAllText(Path.Combine(root,"bin","AOgame.exe"),"INERT PROVIDER ID FIXTURE");string log=Path.Combine(root,"Personal","Logs","mods.txt");File.WriteAllText(log,"");
            fixtureDeliveryClock=delegate {return 0;};SetCandidates(new[]{root});AttachRoot(root);string file=Path.Combine(Bridge.Addon(root),"Initial.lua");
            GameProviderSwitchFixture(root,log,file);capture.Checked=false;key.Text="";SelectProvider(TranslationServices.MyMemoryProvider);ClearServiceStatus(false);ResetGameProviderSwitch();
            string revision=publishedRevision,idA=Guid.NewGuid().ToString("N"),idB=Guid.NewGuid().ToString("N");
            Func<string,string,string> wire=delegate(string id,string provider) {return "CBRETURN|PROVIDER|"+revision+"|"+provider+"|"+id;};
            ObserveProviderRequest(wire(idA,"google"));Tick().GetAwaiter().GetResult();string payload=File.ReadAllText(file);
            check(Provider==TranslationServices.GoogleProvider&&gameProviderAckRevision==revision&&gameProviderAckRequestId==idA&&payload.Contains("providerAckRequestId=\""+idA+"\""),"modern A lost its request ID in its actual-provider ACK");
            ObserveProviderRequest(wire(idB,"free"));Tick().GetAwaiter().GetResult();payload=File.ReadAllText(file);
            check(Provider==TranslationServices.FreeProvider&&gameProviderAckRevision==revision&&gameProviderAckRequestId==idB&&payload.Contains("providerAckRevision=\""+revision+"\"")&&payload.Contains("providerAckRequestId=\""+idB+"\""),"B from the same snapshot was rejected as already acknowledged A");
            ObserveProviderRequest(wire(idA,"google"));ObserveProviderRequest(wire(idB,"mymemory"));ObserveProviderRequest("CBRETURN|PROVIDER|"+revision+"|google");Tick().GetAwaiter().GetResult();
            check(Provider==TranslationServices.FreeProvider&&gameProviderAckRequestId==idB&&pendingGameProviderSwitch==null,"old A replay or legacy same-revision request rolled B back");
            string idC=Guid.NewGuid().ToString("N"),idD=Guid.NewGuid().ToString("N");
            using(var inflight=new System.Threading.CancellationTokenSource()) {
                activeRequest=inflight;SetBusy(true);ObserveProviderRequest(wire(idC,"google"));ObserveProviderRequest(wire(idD,"mymemory"));ObserveProviderRequest(wire(idC,"google"));ObserveProviderRequest("CBRETURN|PROVIDER|"+revision+"|google");
                Tick().GetAwaiter().GetResult();
                check(Provider==TranslationServices.FreeProvider&&!inflight.IsCancellationRequested&&pendingGameProviderSwitch!=null&&pendingGameProviderSwitch.RequestId==idD&&gameProviderAckRequestId==idB,"busy modern B did not supersede queued A or disturbed the in-flight service");
                activeRequest=null;SetBusy(false);Tick().GetAwaiter().GetResult();
            }
            check(Provider==TranslationServices.MyMemoryProvider&&gameProviderAckRequestId==idD&&gameProviderAckRevision==revision&&pendingGameProviderSwitch==null,"latest busy control request was not applied at idle");
            string rejectedId=Guid.NewGuid().ToString("N");ObserveProviderRequest(wire(rejectedId,"deepseek"));Tick().GetAwaiter().GetResult();payload=File.ReadAllText(file);
            check(Provider==TranslationServices.MyMemoryProvider&&gameProviderAckRequestId==rejectedId&&serviceStatus!=null&&serviceStatus.State=="warning"&&payload.Contains("providerAckRequestId=\""+rejectedId+"\""),"rejected modern target lost its exact ID or actual-provider ACK");
            string retryId=Guid.NewGuid().ToString("N"),backup=file+".provider-id-fixture";File.Move(file,backup);Directory.CreateDirectory(file);
            try {ObserveProviderRequest(wire(retryId,"google"));Tick().GetAwaiter().GetResult();check(Provider==TranslationServices.GoogleProvider&&gameProviderAckRequestId==retryId&&gameProviderAckRevision==revision&&servicePublishPending,"failed publication forgot the applied modern ACK pair");}
            finally {Directory.Delete(file);File.Move(backup,file);}
            Tick().GetAwaiter().GetResult();payload=File.ReadAllText(file);check(!servicePublishPending&&payload.Contains("providerAckRequestId=\""+retryId+"\"")&&payload.Contains("providerAckRevision=\""+revision+"\""),"modern ACK pair did not survive atomic publication retry");
            foreach(string badId in new[]{"",new string('a',31),new string('A',32),new string('g',32),new string('a',33)}) {ObserveProviderRequest(wire(badId,"free"));bool invalid=false;try {Bridge.Publish(root,rows,false,true,providerAckRevision:revision,providerAckRequestId:badId);}catch(IOException) {invalid=true;}check(invalid&&File.ReadAllText(file)==payload&&pendingGameProviderSwitch==null,"invalid request/ACK ID changed current provider state or replaced valid data");}
            bool missingRevision=false;try {Bridge.Publish(root,rows,false,true,providerAckRequestId:Guid.NewGuid().ToString("N"));}catch(IOException) {missingRevision=true;}check(missingRevision&&File.ReadAllText(file)==payload,"modern ACK ID without its snapshot revision was published");
            ObserveProviderRequest(wire(Guid.NewGuid().ToString("N"),"unknown"));ObserveProviderRequest("CBRETURN|PROVIDER|staleProviderIdRevision|free|"+Guid.NewGuid().ToString("N"));check(pendingGameProviderSwitch==null,"invalid target or stale snapshot accepted a modern provider request");
            for(int index=0;index<520;index++) {string id=Guid.NewGuid().ToString("N");ObserveProviderRequest(wire(id,"google"));ApplyPendingProviderSwitch();}
            check(providerRequestsSeen.Count==512&&providerRequestOrder.Count==512,"modern provider request replay cache grew without a bound");
            // The previous receipt test left a failed row on disk. Start this
            // case with no foreign work that a resume could send for translation.
            rows.Clear();RecordRevision(PublishRows(root,rows,false),false);
            capture.Checked=true;SelectProvider(TranslationServices.MyMemoryProvider);
            string switchId=Guid.NewGuid().ToString("N");revision=publishedRevision;draftInput.Text="12345";
            var quota=new DeepSeekException(429,"OFFLINE QUOTA FIXTURE",TranslationFailureKind.QuotaExhausted);
            try {
                fixtureDraftTranslation=delegate {
                    // The click is already in mods.txt but the next one-second
                    // timer has not consumed it when the old provider fails.
                    File.AppendAllText(log,wire(switchId,"google")+"\n");
                    throw quota;
                };
                DraftToGame(false).GetAwaiter().GetResult();
            }finally {fixtureDraftTranslation=null;}
            check(!busy&&capture.Checked&&Provider==TranslationServices.GoogleProvider&&gameProviderAckRequestId==switchId&&serviceStatus==null&&next<=DateTime.UtcNow,"outgoing draft quota blocked the next service or lost its request ID at idle");
            var diagnostic=DiagnosticSnapshot();
            check(diagnostic.LastServiceProvider==TranslationServices.MyMemoryProvider&&diagnostic.LastServiceFailure=="quota_exhausted"&&
                diagnostic.LastServiceHttpStatus==0&&diagnostic.LastServiceFailureAgeSeconds==0&&diagnostic.ServiceState==null,
                "provider switch erased failure history, attributed it to the wrong service or invented an HTTP status");
            check(buffer.Count==0,"draft provider fixture unexpectedly queued chat");
            Tick().GetAwaiter().GetResult();payload=File.ReadAllText(file);
            check(payload.Contains("providerAckRequestId=\""+switchId+"\"")&&payload.Contains("capture=true")&&!payload.Contains("serviceState="),"modern replacement did not publish its own active status");
            foreach(string target in new[]{"mymemory","deepseek"}) {
                SelectProvider(TranslationServices.MyMemoryProvider);capture.Checked=true;SetBusy(true);revision=publishedRevision;
                ObserveProviderRequest(wire(Guid.NewGuid().ToString("N"),target));
                ReportServiceFailure(quota,Provider,true);FinishTranslation();
                check(!capture.Checked&&Provider==TranslationServices.MyMemoryProvider&&serviceStatus!=null&&serviceStatus.State=="error","unchanged or unconfigured provider bypassed a quota pause");
            }
            capture.Checked=true;SetBusy(true);revision=publishedRevision;
            ObserveProviderRequest(wire(Guid.NewGuid().ToString("N"),"google"));
            capture.Checked=false;FinishTranslation();
            check(!capture.Checked&&pendingGameProviderSwitch==null&&Provider==TranslationServices.MyMemoryProvider,"manual pause allowed an outstanding switch to restart capture");
            capture.Checked=true;SetBusy(true);revision=publishedRevision;switchId=Guid.NewGuid().ToString("N");
            ObserveProviderRequest(wire(switchId,"google"));
            var failedRow=new Row {id="switch-quota",automatic=true,channel=-2,original="Please retry this fixture after switching."};
            ProcessFailure(failedRow,captureEpoch,root,quota);FinishTranslation();
            Row recovered=buffer.Take();
            check(capture.Checked&&Provider==TranslationServices.GoogleProvider&&gameProviderAckRequestId==switchId&&recovered!=null&&recovered.id==failedRow.id&&buffer.Count==0&&buffer.ReadyCount==0,"replacement service did not recover the outgoing failure exactly once");
            Console.WriteLine("PASS: modern provider A/B from one snapshot keep distinct ACK IDs, old A/legacy replays cannot roll back B, latest busy request applies only at idle, rejected targets and failed publications retain exact actual-provider ACK pairs, malformed IDs preserve valid output, replay memory bounded; legacy provider fixture retained; no network/game/clipboard");
        } finally {activeRequest=null;pendingGameProviderSwitch=null;currentRoot=null;if(Directory.Exists(root))Directory.Delete(root,true);}
    }
    void ComposeFailureFixture(string root,string draftFile) {
        const string privateError="PRIVATE_ERROR_SENTINEL https://private.invalid/?key=sk-private-fixture PRIVATE_CHAT_FIXTURE";
        foreach(string provider in TranslationServices.ProviderIds) {
            capture.Checked=true;gameReady=true;
            var request=new ComposeRequest {Id=Guid.NewGuid().ToString("N"),Language="en",Root=root,Input="123456"};
            var error=new DeepSeekException(429,privateError,provider==TranslationServices.MyMemoryProvider?TranslationFailureKind.QuotaExhausted:TranslationFailureKind.Unknown);
            ReportDraftFailure(request,error,provider,false);string expected=TranslationServices.ComposeFailureMessage(error,provider);
            string payload=File.ReadAllText(draftFile);
            if(composeStatus.State!="failed"||composeStatus.Message!=expected||draftState.Text!=expected||lastFailure!=expected||!payload.Contains("composeMessageGbk=\""+Bridge.Hex(expected)+"\"")||!payload.Contains("composeRequestId=\""+request.Id+"\""))throw new Exception("Controlled compose failure did not reach the existing game protocol");
            if(payload.Contains("PRIVATE_ERROR")||payload.Contains(Bridge.Hex(privateError))||status.Text.Contains("PRIVATE_ERROR")||draftState.Text.Contains("PRIVATE_ERROR")||pendingDraft!=null)throw new Exception("Compose exception details leaked or failure created a draft");
        }
        // Exercise the real async catch with a local neutral draft: no provider
        // request is needed, but publishing Initial.lua genuinely fails on disk.
        int previousProvider=providerChoice.SelectedIndex;providerChoice.SelectedIndex=0;capture.Checked=true;gameReady=true;
        var fillRequest=new ComposeRequest {Id=Guid.NewGuid().ToString("N"),Language="en",Root=root,Epoch=captureEpoch,Input="765432"};
        string original=draftFile+".failure-fixture";File.Move(draftFile,original);Directory.CreateDirectory(draftFile);
        try {
            DraftToGame(true,fillRequest).GetAwaiter().GetResult();
            if(pendingDraft!=null||composeStatus.State!="failed"||!composeStatus.Message.Contains("译文已就绪")||!composeStatus.Message.Contains("未能填入")||CopyableDraft()!="765432"||!composePublishPending)throw new Exception("Actual publish failure lost the translated preview or reported translation failure");
        }finally {Directory.Delete(draftFile);File.Move(original,draftFile);providerChoice.SelectedIndex=previousProvider;}
        PublishCompose();string restored=File.ReadAllText(draftFile);
        if(composePublishPending||!restored.Contains("composeState=\"failed\"")||!restored.Contains("composeMessageGbk=\""+Bridge.Hex(composeStatus.Message)+"\"")||restored.Contains("draftGbk"))throw new Exception("Recovered publish failed to deliver fill-stage error safely");
        next=DateTime.MinValue;Console.WriteLine("PASS: game compose failure reason publication, private error redaction and real failed draft publication preserves copyable translation; no network");
    }
    void ComposeFixture(string log,string root,string draftFile,string directory,string stem) {
        // Earlier UI fixtures intentionally retain failed chat rows. Resuming
        // capture here must not recover them into unrelated provider work and
        // advance this compose-only fixture's synthetic cooldown.
        var previousRows=Bridge.UpsertRows(new List<Row>(),rows);
        var previousRetries=new Dictionary<string,RecoveryBackoff>(recoveryRetries,StringComparer.Ordinal);
        DateTime previousRecoveryScan=nextRecoveryScanUtc;var previousTranslation=fixtureDraftTranslation;
        try {buffer.ClearQueue();rows.Clear();ComposeFixtureCore(log,root,draftFile,directory,stem);}
        finally {
            fixtureDraftTranslation=previousTranslation;buffer.ClearQueue();rows.Clear();rows.AddRange(previousRows);
            recoveryRetries.Clear();foreach(var entry in previousRetries)recoveryRetries[entry.Key]=entry.Value;nextRecoveryScanUtc=previousRecoveryScan;
            RecordRevision(PublishRows(root,rows,capture.Checked),false);
        }
    }
    void ComposeFixtureCore(string log,string root,string draftFile,string directory,string stem) {
        ComposeFailureFixture(root,draftFile);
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
        int replacementTranslations=0;
        fixtureDraftTranslation=delegate(string input,string language,System.Threading.CancellationToken token) {token.ThrowIfCancellationRequested();replacementTranslations++;return Task.FromResult(input);};
        DateTime replacementCooldown=DateTime.UtcNow.AddSeconds(45);next=replacementCooldown;
        id=Guid.NewGuid().ToString("N");string replacementWire="CBRETURN|COMPOSE|"+id+"|en|"+publishedRevision+"|"+Bridge.HexDraft("345678");ObserveCompose(replacementWire);
        if(pendingDraft!=null||queuedCompose==null||queuedCompose.Id!=id||composeStatus.Id!=id||composeStatus.State!="queued")throw new Exception("Explicit game retry did not supersede the previous game-origin draft.");
        string replacementRevision=publishedRevision;queuedMessage=draftState.Text;
        foreach(string receipt in new[]{"WAITING","FAILED","APPLIED"})ObserveDraftReceipt("CBRETURN|DRAFT_"+receipt+"|"+replacementDraft);
        if(pendingDraft!=null||queuedCompose==null||queuedCompose.Id!=id||composeStatus.Id!=id||composeStatus.State!="queued"||draftState.Text!=queuedMessage||publishedRevision!=replacementRevision||next!=replacementCooldown||replacementTranslations!=0)throw new Exception("Old game receipts changed the queued replacement or its cooldown.");
        Tick().GetAwaiter().GetResult();
        if(pendingDraft!=null||queuedCompose==null||queuedCompose.Id!=id||composeStatus.Id!=id||composeStatus.State!="queued"||next!=replacementCooldown||replacementTranslations!=0)throw new Exception("Replacement game input skipped the active provider cooldown.");
        // Advance the synthetic gate, never wait for a real provider interval.
        next=DateTime.MinValue;Tick().GetAwaiter().GetResult();
        if(pendingDraft==null||pendingDraft.Id==replacementDraft||pendingDraftComposeId!=id||composeStatus.State!="ready"||draftPreview.Text!="345678")throw new Exception("Old game receipt completed or blocked the explicit replacement request.");
        string completedReplacement=pendingDraft.Id;DateTime replacementExpiry=pendingDraftExpiresUtc;
        ObserveCompose(replacementWire);foreach(string receipt in new[]{"WAITING","FAILED","APPLIED"})ObserveDraftReceipt("CBRETURN|DRAFT_"+receipt+"|"+replacementDraft);Tick().GetAwaiter().GetResult();
        if(replacementTranslations!=1||pendingDraft==null||pendingDraft.Id!=completedReplacement||pendingDraftExpiresUtc!=replacementExpiry||pendingDraftComposeId!=id||composeStatus.Id!=id||composeStatus.State!="ready"||queuedCompose!=null||activeCompose!=null)throw new Exception("Replacement replay or old receipts retranslated/completed the new draft or renewed its lease.");
        ObserveDraftReceipt("CBRETURN|DRAFT_APPLIED|"+completedReplacement);if(pendingDraft!=null||composeStatus.Id!=id||composeStatus.State!="complete")throw new Exception("Replacement game receipt did not complete.");
        fixtureDraftTranslation=null;
        Console.WriteLine("PASS: explicit replacement retains its ID through cooldown, old WAITING/FAILED/APPLIED receipts neither bypass the gate nor complete it, one translation after synthetic gate release and unchanged draft ID/deadline on replay; no provider request");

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
        draftLanguage.SelectedIndex=1;ShowRecovery();CaptureImage(Path.Combine(directory,stem+"-compose-english.png"),true);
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
    public void RunComposeLifecycleTests() {
        string root=Path.Combine(Path.GetTempPath(),"lb-compose-lifecycle-"+Guid.NewGuid().ToString("N"));
        Action<bool,string> check=delegate(bool ok,string message) {if(!ok)throw new InvalidOperationException("Compose lifecycle fixture: "+message);};
        try {
            Directory.CreateDirectory(Path.Combine(root,"bin"));Directory.CreateDirectory(Path.Combine(root,"data"));Directory.CreateDirectory(Path.Combine(root,"Personal","Logs"));
            File.WriteAllText(Path.Combine(root,"bin","AOgame.exe"),"INERT COMPOSE LIFECYCLE FIXTURE");string log=Path.Combine(root,"Personal","Logs","mods.txt");File.WriteAllText(log,"");
            long deliveryClock=0;fixtureDeliveryClock=delegate {return deliveryClock;};SetCandidates(new[]{root});AttachRoot(root);
            string file=Path.Combine(Bridge.Addon(root),"Initial.lua"),initialSession=publishedRevision+"-1";
            ObserveCaptureSession("CBRETURN|SESSION|"+publishedRevision+"|"+initialSession,DateTime.UtcNow);
            Func<string,string> ready=delegate(string input) {
                string id=Guid.NewGuid().ToString("N");next=DateTime.MinValue;ObserveCompose("CBRETURN|COMPOSE|"+id+"|en|"+publishedRevision+"|"+Bridge.HexDraft(input));Tick().GetAwaiter().GetResult();
                check(pendingDraft!=null&&pendingDraftComposeId==id&&pendingDraft.ComposeRequestId==id&&composeStatus.Id==id&&composeStatus.State=="ready"&&queuedCompose==null&&activeCompose==null,"explicit game request did not publish its own ready draft");return id;
            };
            string firstId=ready("123456"),firstDraft=pendingDraft.Id,firstWire="CBRETURN|COMPOSE|"+firstId+"|en|"+publishedRevision+"|313233343536";
            ObserveCompose("CBRETURN|COMPOSE_CANCEL|"+firstId+"|oldRevision");ObserveCompose("CBRETURN|COMPOSE_CANCEL|"+Guid.NewGuid().ToString("N")+"|"+publishedRevision);
            check(pendingDraft!=null&&pendingDraft.Id==firstDraft,"stale revision or unrelated ID cancelled A");
            ObserveCompose("CBRETURN|COMPOSE_CANCEL|"+firstId+"|"+publishedRevision);
            check(pendingDraft==null&&pendingDraftComposeId==null&&composeStatus.State=="cancelled"&&composeStatus.DraftRevision==null&&!File.ReadAllText(file).Contains("draftRevision=")&&CopyableDraft()=="123456","cancelled ready A retained a fillable association or lost its copyable preview");
            ObserveCompose(firstWire);Tick().GetAwaiter().GetResult();check(queuedCompose==null&&pendingDraft==null,"cancelled A was automatically replayed");
            string secondId=ready("234567"),secondDraft=pendingDraft.Id;DateTime secondExpiry=pendingDraftExpiresUtc;
            ObserveDraftReceipt("CBRETURN|DRAFT_WAITING|"+firstDraft);ObserveDraftReceipt("CBRETURN|DRAFT_APPLIED|"+firstDraft);ObserveCompose("CBRETURN|COMPOSE_CANCEL|"+firstId+"|"+publishedRevision);
            ObserveDraftReceipt("CBRETURN|DRAFT_WAITING|"+secondDraft);PublishReading();
            check(pendingDraft!=null&&pendingDraft.Id==secondDraft&&pendingDraftExpiresUtc==secondExpiry&&composeStatus.Id==secondId&&composeStatus.State=="ready"&&File.ReadAllText(file).Contains("composeDraftRevision=\""+secondDraft+"\""),"old A receipt/cancel changed B or republishing renewed its ID/lease");
            ObserveCompose("CBRETURN|COMPOSE_CANCEL|"+secondId+"|"+publishedRevision);
            QueueDraft("Independent manual draft","en");string manualDraft=pendingDraft.Id;DateTime manualExpiry=pendingDraftExpiresUtc;
            ObserveCompose("CBRETURN|COMPOSE_CANCEL|"+secondId+"|"+publishedRevision);lastGameSeenUtc=DateTime.UtcNow.AddSeconds(-36);Tick().GetAwaiter().GetResult();
            check(!gameReady&&pendingDraft!=null&&pendingDraft.Id==manualDraft&&pendingDraftComposeId==null&&pendingDraftExpiresUtc==manualExpiry&&File.ReadAllText(file).Contains("draftRevision=\""+manualDraft+"\"")&&!File.ReadAllText(file).Contains("composeDraftRevision="),"old cancel or connection timeout removed/adopted an independent manual draft");
            ObserveGameHeartbeat("CBRETURN|HEARTBEAT|"+publishedRevision+"|1",DateTime.UtcNow);ObserveCaptureSession("CBRETURN|SESSION|"+publishedRevision+"|manualCapture-2",DateTime.UtcNow);
            check(pendingDraft!=null&&pendingDraft.Id==manualDraft,"capture restart removed an independent manual draft");ObserveDraftReceipt("CBRETURN|DRAFT_APPLIED|"+manualDraft);

            SetBusy(true);string queuedId=Guid.NewGuid().ToString("N"),queuedWire="CBRETURN|COMPOSE|"+queuedId+"|en|"+publishedRevision+"|333435363738";ObserveCompose(queuedWire);
            check(queuedCompose!=null&&queuedCompose.Id==queuedId,"queued disconnect setup failed");ObserveGameHeartbeat("CBRETURN|HEARTBEAT|"+publishedRevision+"|0",DateTime.UtcNow);SetBusy(false);
            check(queuedCompose==null&&activeCompose==null&&pendingDraft==null&&composeStatus.State=="cancelled"&&!gameReady,"explicit disconnect retained queued compose");ObserveCompose(queuedWire);Tick().GetAwaiter().GetResult();check(queuedCompose==null&&pendingDraft==null,"disconnect replayed an old queued request");
            string timedId=ready("345678"),timedDraft=pendingDraft.Id,renewedRevision=publishedRevision;lastGameSeenUtc=DateTime.UtcNow.AddSeconds(-36);
            File.AppendAllText(log,"CBRETURN|HEARTBEAT|"+renewedRevision+"|1\n");Tick().GetAwaiter().GetResult();
            check(gameReady&&pendingDraft==null&&pendingDraftComposeId==null&&composeStatus.Id==timedId&&composeStatus.State=="cancelled"&&!File.ReadAllText(file).Contains("draftRevision="),"a new heartbeat revived an old pending draft before timeout cleanup");
            ObserveDraftReceipt("CBRETURN|DRAFT_APPLIED|"+timedDraft);ObserveCompose("CBRETURN|COMPOSE|"+timedId+"|en|"+publishedRevision+"|333435363738");Tick().GetAwaiter().GetResult();check(pendingDraft==null&&queuedCompose==null,"late receipt or duplicate timed-out ID restarted A");

            foreach(bool helperTimedOut in new[]{true,false})foreach(bool lateError in new[]{false,true}) {
                var completion=new TaskCompletionSource<string>();System.Threading.CancellationToken interrupted=default(System.Threading.CancellationToken);var context=System.Threading.SynchronizationContext.Current;
                try {
                    System.Threading.SynchronizationContext.SetSynchronizationContext(null);fixtureDraftTranslation=delegate(string input,string language,System.Threading.CancellationToken token) {interrupted=token;return completion.Task;};
                    string activeId=Guid.NewGuid().ToString("N");next=DateTime.MinValue;ObserveCompose("CBRETURN|COMPOSE|"+activeId+"|en|"+publishedRevision+"|343536373839");Task running=Tick();
                    check(!running.IsCompleted&&drafting&&busy&&activeCompose!=null&&activeCompose.Id==activeId&&composeStatus.State=="processing","deferred translation did not enter the actual active compose path");
                    if(helperTimedOut) {
                        lastGameSeenUtc=DateTime.UtcNow.AddSeconds(-36);Tick().GetAwaiter().GetResult();
                        check(interrupted.IsCancellationRequested&&activeCompose==null&&queuedCompose==null&&pendingDraft==null&&composeStatus.Id==activeId&&composeStatus.State=="cancelled","active timeout retained request ownership or its provider request");
                    } else {
                        // The game can end its 15-second snapshot lease while
                        // this helper's heartbeat is still below 35 seconds.
                        deliveryClock+=16001;lastGameSeenUtc=DateTime.UtcNow.AddSeconds(-16);Tick().GetAwaiter().GetResult();
                        check(gameReady&&HasGameConnection(root,true,DateTime.UtcNow)&&!interrupted.IsCancellationRequested&&activeCompose!=null&&activeCompose.Id==activeId&&composeStatus.State=="processing","game-only lease expiry incorrectly ended healthy in-flight A");
                        ObserveGameHeartbeat("CBRETURN|HEARTBEAT|"+publishedRevision+"|1",DateTime.UtcNow);
                    }
                    secondId=Guid.NewGuid().ToString("N");string retryWire="CBRETURN|COMPOSE|"+secondId+"|en|"+publishedRevision+"|343536373839";File.AppendAllText(log,retryWire+"\n");Tick().GetAwaiter().GetResult();
                    check(interrupted.IsCancellationRequested&&activeCompose==null&&queuedCompose!=null&&queuedCompose.Id==secondId&&composeStatus.Id==secondId&&composeStatus.State=="queued","explicit B without A cancel was silently dropped or failed to cancel A");
                    ObserveCompose(retryWire);check(queuedCompose!=null&&queuedCompose.Id==secondId&&Regex.Matches(File.ReadAllText(log),"CBRETURN\\|COMPOSE\\|"+secondId+"\\|").Count==1,"explicit B identity was lost or automatically resubmitted");
                    bool staleBlocked=false;try {QueueDraft("456789","en",activeId);}catch(IOException) {staleBlocked=true;}
                    check(staleBlocked&&queuedCompose!=null&&queuedCompose.Id==secondId&&composeStatus.Id==secondId&&composeStatus.State=="queued"&&pendingDraft==null,"late A translation replaced or blocked the explicit retry B");
                    if(lateError)completion.SetException(new IOException("synthetic retired A failure"));else completion.SetResult("456789");running.GetAwaiter().GetResult();
                    check(!busy&&!drafting&&activeCompose==null&&activeRequest==null&&queuedCompose!=null&&queuedCompose.Id==secondId&&composeStatus.Id==secondId&&composeStatus.State=="queued"&&pendingDraft==null&&serviceStatus==null,"retired A result/error continuation overwrote B or reported a stale service failure");
                } finally {fixtureDraftTranslation=null;System.Threading.SynchronizationContext.SetSynchronizationContext(context);}
                bool sawProcessing=false;int retryTranslations=0;
                try {
                    fixtureDraftTranslation=delegate(string input,string language,System.Threading.CancellationToken token) {retryTranslations++;sawProcessing=composeStatus!=null&&composeStatus.Id==secondId&&composeStatus.State=="processing";return Task.FromResult("456789");};
                    next=DateTime.MinValue;Tick().GetAwaiter().GetResult();check(sawProcessing&&retryTranslations==1&&pendingDraft!=null&&pendingDraftComposeId==secondId&&composeStatus.State=="ready","explicit retry B did not progress queued/processing/ready after cancelled A exited");
                    string retryDraft=pendingDraft.Id;DateTime retryExpiry=pendingDraftExpiresUtc;Tick().GetAwaiter().GetResult();check(retryTranslations==1&&pendingDraft!=null&&pendingDraft.Id==retryDraft&&pendingDraftExpiresUtc==retryExpiry,"repeat Tick translated B again or renewed its draft");ObserveDraftReceipt("CBRETURN|DRAFT_APPLIED|"+retryDraft);
                } finally {fixtureDraftTranslation=null;}
            }

            firstId=ready("567890");firstDraft=pendingDraft.Id;string retainedSession=activeCaptureSession;
            ObserveCaptureSession("CBRETURN|SESSION|oldRevision|staleCapture-3",DateTime.UtcNow);ObserveCaptureSession("CBRETURN|SESSION|"+publishedRevision+"|"+retainedSession,DateTime.UtcNow);
            check(pendingDraft!=null&&pendingDraft.Id==firstDraft,"stale or periodic same-session receipt cancelled a live draft");
            ObserveCaptureSession("CBRETURN|SESSION|"+publishedRevision+"|newCapture-3",DateTime.UtcNow);
            check(gameReady&&pendingDraft==null&&queuedCompose==null&&activeCompose==null&&composeStatus.Id==firstId&&composeStatus.State=="cancelled"&&!File.ReadAllText(file).Contains("draftRevision="),"new game session retained the prior session's compose draft");
            Tick().GetAwaiter().GetResult();check(pendingDraft==null&&queuedCompose==null,"session replacement automatically retransmitted old input");

            firstId=ready("678901");string backup=file+".blocked-fixture";File.Move(file,backup);Directory.CreateDirectory(file);
            try {
                ObserveGameHeartbeat("CBRETURN|HEARTBEAT|"+publishedRevision+"|0",DateTime.UtcNow);
                check(pendingDraft==null&&pendingDraftComposeId==null&&draftCleanupRoot==root&&composePublishPending&&composeStatus.Id==firstId&&composeStatus.State=="cancelled"&&!draftTranslate.Enabled,"failed disconnect cleanup forgot its retry or allowed a stale pending draft");
            } finally {Directory.Delete(file);File.Move(backup,file);}
            Tick().GetAwaiter().GetResult();check(draftCleanupRoot==null&&!composePublishPending&&pendingDraft==null&&queuedCompose==null&&!File.ReadAllText(file).Contains("draftRevision="),"recovered write did not clear stale draft/status without resend");
            secondId=ready("789012");check(pendingDraftComposeId==secondId,"cleanup recovery did not allow an explicit new retry");ObserveDraftReceipt("CBRETURN|DRAFT_APPLIED|"+pendingDraft.Id);
            SetBusy(true);firstId=Guid.NewGuid().ToString("N");ObserveCompose("CBRETURN|COMPOSE|"+firstId+"|en|"+publishedRevision+"|383930313233");secondId=Guid.NewGuid().ToString("N");ObserveCompose("CBRETURN|COMPOSE|"+secondId+"|en|"+publishedRevision+"|383930313233");
            ObserveCompose("CBRETURN|COMPOSE|"+firstId+"|en|"+publishedRevision+"|383930313233");ObserveCompose("CBRETURN|COMPOSE_CANCEL|"+firstId+"|"+publishedRevision);
            check(queuedCompose!=null&&queuedCompose.Id==secondId&&composeStatus.Id==secondId&&composeStatus.State=="queued","queued B replacement was rolled back by old A replay/cancel");SetBusy(false);next=DateTime.MinValue;Tick().GetAwaiter().GetResult();check(pendingDraft!=null&&pendingDraftComposeId==secondId,"explicit queued B did not finish");ObserveDraftReceipt("CBRETURN|DRAFT_APPLIED|"+pendingDraft.Id);

            firstId=ready("890123");firstDraft=pendingDraft.Id;secondId=Guid.NewGuid().ToString("N");backup=file+".replacement-fixture";File.Move(file,backup);Directory.CreateDirectory(file);
            try {
                ObserveCompose("CBRETURN|COMPOSE|"+secondId+"|en|"+publishedRevision+"|393031323334");Tick().GetAwaiter().GetResult();
                check(pendingDraft==null&&pendingDraftComposeId==null&&draftCleanupRoot==root&&queuedCompose!=null&&queuedCompose.Id==secondId&&composeStatus.Id==secondId&&composeStatus.State=="queued","ready A cleanup failure discarded or prematurely started explicit B");
            } finally {Directory.Delete(file);File.Move(backup,file);}
            next=DateTime.MinValue;Tick().GetAwaiter().GetResult();ObserveDraftReceipt("CBRETURN|DRAFT_APPLIED|"+firstDraft);
            check(draftCleanupRoot==null&&pendingDraft!=null&&pendingDraft.Id!=firstDraft&&pendingDraftComposeId==secondId&&composeStatus.State=="ready","ready A replacement failed to recover or accepted A's late receipt");ObserveDraftReceipt("CBRETURN|DRAFT_APPLIED|"+pendingDraft.Id);

            SetBusy(true);firstId=Guid.NewGuid().ToString("N");ObserveCompose("CBRETURN|COMPOSE|"+firstId+"|en|"+publishedRevision+"|313233343536");QueueDraft("Independent manual draft beside queued compose","en");manualDraft=pendingDraft.Id;manualExpiry=pendingDraftExpiresUtc;
            secondId=Guid.NewGuid().ToString("N");ObserveCompose("CBRETURN|COMPOSE|"+secondId+"|en|"+publishedRevision+"|313233343536");SetBusy(false);Tick().GetAwaiter().GetResult();
            check(pendingDraft!=null&&pendingDraft.Id==manualDraft&&pendingDraftComposeId==null&&pendingDraftExpiresUtc==manualExpiry&&queuedCompose!=null&&queuedCompose.Id==secondId&&composeStatus.State=="queued"&&!File.ReadAllText(file).Contains("composeDraftRevision="),"A replacement discarded/adopted independent manual draft or skipped its wait gate");
            ObserveDraftReceipt("CBRETURN|DRAFT_APPLIED|"+manualDraft);next=DateTime.MinValue;Tick().GetAwaiter().GetResult();check(pendingDraft!=null&&pendingDraftComposeId==secondId&&composeStatus.State=="ready","B did not continue after the independent manual draft finished");ObserveDraftReceipt("CBRETURN|DRAFT_APPLIED|"+pendingDraft.Id);
            Console.WriteLine("PASS: explicit B replaces queued/active/ready A even after game-only 15s lease expiry while helper remains under 35s, B reaches queued/processing/ready without A cancel/replay, late A result/error isolation, atomic cleanup retry and independent manual wait gate; no network/game/clipboard or automatic request resend");
            Console.WriteLine("PASS: ready A cancellation removes draft/association, old IDs/receipts isolate B, explicit disconnect and 35s timeout clean queued/active/ready compose, new heartbeat does not revive old pending, valid session restart cancels old work, cleanup retries after write failure, manual draft/preview/ID/deadline remain independent; explicit retry only, no network/game/clipboard");
        } finally {CancelRequest();activeRequest=null;queuedCompose=activeCompose=null;pendingDraft=null;pendingDraftRoot=pendingDraftComposeId=draftCleanupRoot=null;currentRoot=null;if(Directory.Exists(root))Directory.Delete(root,true);}
    }
    void DiagnosticsFixture(string directory) {
        const string privateText="PRIVATE_APP_DIAGNOSTICS_SENTINEL";
        string previousKey=key.Text,previousLog=status.Text,previousInput=draftInput.Text,previousPreview=draftPreview.Text;
        ServiceStatus previousService=serviceStatus;string previousServiceRoot=serviceStatusRoot;
        Func<string> previousChooser=diagnosticsSavePath;int previousTab=tabs.SelectedIndex;bool previousVisible=runtimeDetails.Visible;
        int queued=buffer.Count;long translated=buffer.Translated;bool capturing=capture.Checked;
        try {
            tabs.SelectedIndex=2;runtimeDetails.Visible=true;detailsToggle.Text="收起故障排查";
            key.Text=privateText;status.AppendText(privateText);draftInput.Text=privateText;draftPreview.Text=privateText;
            translationCache.Store(Provider,privateText,privateText);serviceStatus=new ServiceStatus {State="warning",Message=privateText};
            string file=Path.Combine(directory,"diagnostics.json");diagnosticsSavePath=delegate {return file;};
            SetBusy(true);diagnosticExport.PerformClick();SetBusy(false);
            string json=File.ReadAllText(file);var values=new JavaScriptSerializer().Deserialize<Dictionary<string,object>>(json);
            if(json.Contains(privateText)||System.Linq.Enumerable.Any(values.Values,delegate(object value) {string text=value as string;return text!=null&&(text.Contains(privateText)||text.Contains(currentRoot));})||values.Count!=34||(int)values["queue_depth"]!=queued||!(bool)values["busy"]||!diagnosticSummary.Text.Contains("已导出"))throw new InvalidOperationException("Actual App diagnostics leaked private fields or failed busy export.");
            diagnosticsSavePath=delegate {return null;};diagnosticExport.PerformClick();
            if(File.ReadAllText(file)!=json||Directory.GetFiles(directory,"diagnostics.json.*.previous").Length!=0)throw new InvalidOperationException("Cancelled diagnostic chooser wrote a file.");
            diagnosticsSavePath=delegate {return Path.Combine(directory,"blocked.txt");};diagnosticExport.PerformClick();
            if(!diagnosticSummary.Text.Contains("导出失败")||File.Exists(Path.Combine(directory,"blocked.txt")))throw new InvalidOperationException("Failed diagnostic export reported success.");
            if(buffer.Count!=queued||buffer.Translated!=translated||capture.Checked!=capturing)throw new InvalidOperationException("Diagnostic export changed translation state.");
            // Review a representative screenshot, not a private-sentinel test log.
            status.Text=previousLog;draftInput.Text=previousInput;draftPreview.Text=previousPreview;
            diagnosticSummary.Text="脱敏诊断导出已通过离线检查。";CaptureImage(Path.Combine(directory,"companion-diagnostics.png"),true);
            Console.WriteLine("PASS: real App export button while busy, fixed privacy allowlist with private key/log/preview/cache sentinels, cancel/error and unchanged capture/queue; no clipboard or remote service");
        }finally {
            key.Text=previousKey;status.Text=previousLog;draftInput.Text=previousInput;draftPreview.Text=previousPreview;
            serviceStatus=previousService;serviceStatusRoot=previousServiceRoot;diagnosticsSavePath=previousChooser;
            runtimeDetails.Visible=previousVisible;detailsToggle.Text=previousVisible?"收起故障排查":"展开故障排查";tabs.SelectedIndex=previousTab;SetBusy(false);
        }
    }
    void CacheFixture() {
        const string input="Please wait at the gate.",translated="请在大门等候。";string value;
        DateTime previousNext=next;long translatedBefore=buffer.Translated,hitsBefore=cacheHits;
        translationCache.Store(Provider,input,translated);
        ReportServiceFailure(new DeepSeekException(429,"SYNTHETIC CACHE FAILURE"),Provider,false);
        ServiceStatus warning=serviceStatus;next=DateTime.UtcNow.AddSeconds(46);DateTime cooldown=next;
        buffer.Observe(new CaptureEvent {Id="cache-remote",Channel=2,Row=new Row {original="Uncached quest instruction"}},true);
        buffer.Observe(new CaptureEvent {Id="cache-first",Channel=2,Row=new Row {who="First player",original=input,capturedAtMs=1796083200123L}},true);
        buffer.Observe(new CaptureEvent {Id="cache-second",Channel=77,Row=new Row {who="Second player",original=input,capturedAtMs=1796083201123L}},true);
        Tick().GetAwaiter().GetResult();Tick().GetAwaiter().GetResult();
        if(buffer.Count!=1||buffer.Translated!=translatedBefore+2||cacheHits!=hitsBefore+2||next!=cooldown||!Object.ReferenceEquals(serviceStatus,warning)||lastFailure!=warning.Message)throw new InvalidOperationException("Cached chat failed priority/cooldown/failure-state isolation.");
        var first=rows[rows.Count-2];var second=rows[rows.Count-1];
        if(first.original!=input||second.original!=input||first.chinese!=translated||second.chinese!=translated||first.who!="First player"||second.who!="Second player"||first.channel!=2||second.channel!=77||first.order>=second.order||first.id==second.id||first.capturedAtMs!=1796083200123L||second.capturedAtMs!=1796083201123L)throw new InvalidOperationException("Cached chat merged distinct messages or lost attribution/order.");
        int previousProvider=providerChoice.SelectedIndex;SelectProvider(TranslationServices.MyMemoryProvider);
        string firstPart=new string('Я',240),secondPart=new string('e',480),combined=firstPart+secondPart;
        translationCache.StoreMyMemorySegment("ru","zh-CN",firstPart,"缓存第一段");translationCache.StoreMyMemorySegment("en","zh-CN",secondPart,"缓存第二段");
        ReportServiceFailure(new DeepSeekException(429,"SYNTHETIC SEGMENT CACHE FAILURE"),Provider,false);warning=serviceStatus;
        next=DateTime.UtcNow.AddSeconds(46);DateTime segmentCooldown=next;long segmentBefore=buffer.Translated,segmentHits=cacheHits;
        buffer.Observe(new CaptureEvent {Id="cache-segments",Channel=2,Row=new Row {who="Segment fixture",original=combined}},true);
        Tick().GetAwaiter().GetResult();
        if(buffer.Count!=1||buffer.Translated!=segmentBefore+1||cacheHits!=segmentHits+1||next!=segmentCooldown||!Object.ReferenceEquals(serviceStatus,warning)||lastFailure!=warning.Message||rows[rows.Count-1].chinese!="缓存第一段缓存第二段")throw new InvalidOperationException("Segment-only cache hit waited, requested or cleared a remote warning.");
        providerChoice.SelectedIndex=previousProvider;
        buffer.ClearQueue();ClearServiceStatus(true);lastFailure=null;next=previousNext;
        translationCache.StoreMyMemorySegment("ru","zh-CN","Сегмент сброса","分段清空哨兵");
        string previousKey=key.Text;key.Text=previousKey+"x";
        if(translationCache.Count!=0)throw new InvalidOperationException("Credential change retained cached chat.");key.Text=previousKey;
        translationCache.Store(Provider,input,translated);translationCache.StoreMyMemorySegment("en","zh-CN","Reset segment","重连分段哨兵");
        string root=currentRoot;AttachRoot(root);buffer.ClearQueue();
        if(translationCache.Count!=0||TryCachedTranslation(input,out value))throw new InvalidOperationException("New game attachment retained cached chat.");
        gameReady=true;lastGameSeenUtc=DateTime.UtcNow;
        Console.WriteLine("PASS: cached chat bypasses cooldown without clearing remote warnings, separate sender/channel/id/order, credential/attachment/exit clear; synthetic text only");
    }
    void ObjectFixture(string log,string root) {
        const string item="【物品：印戒 战争遗产】",green="FF00E526",blue="FF2080FF";
        long maximum=ChatObjects.MaximumSafeInteger,world=ChatObjects.MaximumSafeInteger-1000,play=ChatObjects.MaximumSafeInteger-2000;
        var previousRows=new List<Row>(rows);DateTime previousNext=next;long before=buffer.Translated,displayedBefore=buffer.Displayed,hitsBefore=cacheHits;
        translationCache.Store(Provider,"hi guys","你们好");next=DateTime.UtcNow.AddSeconds(46);DateTime cooldown=next;
        buffer.Observe(new CaptureEvent{Id="object-remote",Channel=2,Row=new Row{original="Uncached synthetic object fixture sentence"}},true);
        string[] originals={"hi guys "+item,item,item+" "+item+" 100g",item};var sourceMetadata=new List<string>();
        File.AppendAllText(log,"CBRETURN|SESSION|"+publishedRevision+"|"+publishedRevision+"-1\n");
        for(int i=0;i<originals.Length;i++) {
            string text=originals[i];bool legacy=i==3;var spans=new List<ChatObjectSpan>();int count=i==2?2:1,after=0;
            for(int j=0;j<count;j++) {int at=text.IndexOf(item,after,StringComparison.Ordinal);spans.Add(new ChatObjectSpan{Start=at,Length=item.Length,Color=legacy?blue:green,ItemId=legacy?0:maximum-i*2-j,CapturedWorldMs=legacy?0:world,CapturedPlayMs=legacy?0:play,HasInteractionMetadata=!legacy});after=at+item.Length;}
            string metadata=ChatObjects.Encode(text,spans);sourceMetadata.Add(metadata);
            File.AppendAllText(log,"CBRETURN|"+(legacy?"CHAT3":"CHAT5")+"|"+publishedRevision+"-1|"+(90+i)+"|-17|"+(legacy?"":(1796083200123L+i*1000L).ToString(System.Globalization.CultureInfo.InvariantCulture)+"|")+Bridge.Hex("Fixture")+"|"+Bridge.Hex(text)+"|"+metadata+"\n");
        }
        for(int i=0;i<originals.Length;i++)Tick().GetAwaiter().GetResult();
        if(buffer.Count!=1||buffer.Translated!=before+1||buffer.Displayed!=displayedBefore+originals.Length+1||cacheHits!=hitsBefore+1||next!=cooldown)throw new InvalidOperationException("Object chat did not finish locally during provider cooldown. queued="+buffer.Count+", translated="+buffer.Translated+"/"+(before+1)+", displayed="+buffer.Displayed+"/"+(displayedBefore+originals.Length+1)+", cacheHits="+cacheHits+"/"+(hitsBefore+1)+", cooldown="+(next==cooldown)+".");
        var saved=Bridge.ReadRows(root);int start=saved.Count-originals.Length;
        if(saved.FindAll(delegate(Row row) {return row.sourceId=="object-remote"&&row.translationState=="pending"&&row.chinese==row.original;}).Count!=1)throw new InvalidOperationException("Remote object fixture original was not immediately retained during cooldown.");
        if(start<0||saved[start].chinese!="你们好 "+item||saved[start+1].chinese!=item||saved[start+2].chinese!=originals[2]||saved[start+3].chinese!=item)throw new InvalidOperationException("English with Chinese equipment or object-only chat disappeared in Process/publication.");
        for(int i=0;i<originals.Length;i++) {
            var output=saved[start+i];bool legacy=i==3;var originalSpans=ChatObjects.Read(output.original,output.objects);var translatedSpans=ChatObjects.Read(output.chinese,output.translatedObjects);int count=i==2?2:1;
            if(output.channel!=-17||output.who!="Fixture"||output.original!=originals[i]||output.objects!=sourceMetadata[i]||output.capturedAtMs!=(legacy?0:1796083200123L+i*1000L)||originalSpans.Count!=count||translatedSpans.Count!=count)throw new InvalidOperationException("Object publication/history lost source ranges, sender or channel.");
            for(int j=0;j<count;j++)foreach(var span in new[]{originalSpans[j],translatedSpans[j]}) {
                if(span.Value!=item||span.Color!=(legacy?blue:green)||span.HasInteractionMetadata==legacy||span.ItemId!=(legacy?0:maximum-i*2-j)||span.CapturedWorldMs!=(legacy?0:world)||span.CapturedPlayMs!=(legacy?0:play))throw new InvalidOperationException("CHAT4 exact item identity/clocks or CHAT3 display-only compatibility changed in actual App Process/history.");
            }
            if(count==2&&(originalSpans[0].ItemId==originalSpans[1].ItemId||translatedSpans[0].ItemId==translatedSpans[1].ItemId||translatedSpans[0].Color!=translatedSpans[1].Color))throw new InvalidOperationException("Same-name/same-color item instances merged in actual App Process/history.");
        }
        buffer.ClearQueue();translationCache.Clear();next=previousNext;rows.Clear();rows.AddRange(previousRows);RecordRevision(PublishRows(root,rows,true),false);
        Console.WriteLine("PASS: CHAT5 captured time and legacy CHAT3 unknown time through actual App queue/Process/publication/history, exact 16-digit item/clock identity in original/translation, same-name/color distinct instances, prose-only local cache without network/cooldown wait and channel attribution; synthetic fixture, no real game tooltip asserted");
    }
    void AllChannelFixture(string log,string root) {
        if(buffer.Count!=0||!capture.Checked||currentRoot!=root)throw new InvalidOperationException("All-channel fixture requires a connected idle capture.");
        long readingRevision=settingsRevision,filteredBefore=buffer.Filtered,translatedBefore=buffer.Translated;int historyCount=rows.Count;
        var legacy=new JavaScriptSerializer().Deserialize<UiPreferences>("{\"HiddenChannels\":[3021,-7654321],\"GameLanguage\":\"en\",\"ReadingFontSize\":26}");
        if(legacy.GameLanguage!="en"||legacy.ReadingFontSize!=26||new JavaScriptSerializer().Serialize(legacy).Contains("HiddenChannels"))throw new InvalidOperationException("Legacy hidden channels were not ignored while preserving other preferences.");
        string initialFile=Path.Combine(Bridge.Addon(root),"Initial.lua");
        if(!Regex.IsMatch(File.ReadAllText(initialFile),@"hiddenChannels=\{\}"))throw new InvalidOperationException("Game publication must clear legacy hidden channels.");
        File.AppendAllText(log,"CBRETURN|SESSION|"+publishedRevision+"|"+publishedRevision+"-1\nCBRETURN|CHAT5|"+publishedRevision+"-1|1|3021|1796083202123||445053|\n");Tick().GetAwaiter().GetResult();
        if(!buffer.Channels.ContainsKey(3021)||buffer.Count!=0||buffer.Translated!=translatedBefore+1||rows.Count!=historyCount+1||rows[rows.Count-1].channel!=3021||rows[rows.Count-1].capturedAtMs!=1796083202123L||Bridge.ReadRows(root)[rows.Count-1].capturedAtMs!=1796083202123L)throw new InvalidOperationException("A newly observed player channel did not translate immediately.");
        DateTime previousNext=next;next=DateTime.UtcNow.AddMinutes(1);
        buffer.Observe(new CaptureEvent{Id="all-channel-positive",Channel=3021,Row=new Row{original="queued channel fixture"}},true);
        buffer.Observe(new CaptureEvent{Id="all-channel-negative",Channel=-7654321,Row=new Row{original="unknown channel fixture"}},true);
        var active=new Row{channel=3021,original="active request fixture",automatic=true};
        using(var request=new System.Threading.CancellationTokenSource()) {
            activeAutomaticRow=active;activeRequest=request;busy=true;
            File.AppendAllText(log,"CBRETURN|FILTER2|stale_revision|3021|1\nCBRETURN|FILTER2|"+publishedRevision+"|3021|1\nCBRETURN|FILTER2|"+publishedRevision+"|-7654321|1\n");Tick().GetAwaiter().GetResult();
            if(request.IsCancellationRequested||buffer.Count!=2||buffer.Filtered!=filteredBefore)throw new InvalidOperationException("A legacy channel command suppressed queued or active player chat.");
            activeRequest=null;activeAutomaticRow=null;busy=false;
        }
        if(buffer.Take().channel!=3021||buffer.Take().channel!=-7654321)throw new InvalidOperationException("All-channel queue lost message attribution/order.");
        if(settingsRevision!=readingRevision||rows.Count!=historyCount+3||!Regex.IsMatch(File.ReadAllText(initialFile),@"hiddenChannels=\{\}"))throw new InvalidOperationException("Legacy channel commands changed font/history or restored hidden preferences.");
        foreach(string source in new[]{"all-channel-positive","all-channel-negative"})if(rows.FindAll(delegate(Row row) {return row.sourceId==source&&row.translationState=="pending"&&row.chinese==row.original;}).Count!=1)throw new InvalidOperationException("All-channel originals were not retained exactly once while translation waited.");
        next=previousNext;
        Console.WriteLine("PASS: legacy hidden preferences discarded, immediate new-channel translation, all signed player channels, obsolete FILTER2 ignored without queue loss or request cancellation, retained history/font revision; synthetic fixture only");
    }
    void LocalLanguageFixture(string root) {
        string savedKeywords=initialHighlightKeywords,savedColor=initialHighlightColor,savedEditor=personalGlossaryEditor.Text;bool savedEnabled=initialHighlightEnabled;long savedRevision=highlightRevision;
        Dictionary<string,string> savedTerms=GameGlossary.GetPersonalTerms();
        try {
            personalGlossaryEditor.Text="DPS=fixture translation";highlightEnabled.Checked=true;highlightKeywordsEditor.Text="saved-keyword";highlightColor.SelectedIndex=1;SaveLocalLanguageSettings();
            if(!initialHighlightEnabled||initialHighlightKeywords!="saved-keyword"||initialHighlightColor!="cyan")throw new InvalidOperationException("Valid language settings did not apply.");
            long appliedRevision=highlightRevision;string appliedHex=Bridge.HexDraft("saved-keyword"),initialFile=Path.Combine(Bridge.Addon(root),"Initial.lua");
            var invalid=new List<string>();for(int i=0;i<21;i++)invalid.Add("keyword"+i);highlightKeywordsEditor.Text=String.Join(Environment.NewLine,invalid.ToArray());highlightEnabled.Checked=false;highlightColor.SelectedIndex=2;
            RecordRevision(PublishRows(root,rows,capture.Checked),false);
            string pending=File.ReadAllText(initialFile);if(!pending.Contains("highlightEnabled=true,highlightKeywordsGbk=\""+appliedHex+"\",highlightColor=\"cyan\"")||highlightRevision!=appliedRevision)throw new InvalidOperationException("Unsaved keyword edits changed or blocked publication.");
            SaveLocalLanguageSettings();if(highlightRevision!=appliedRevision||initialHighlightKeywords!="saved-keyword"||!localLanguageStatus.Text.StartsWith("未保存：",StringComparison.Ordinal))throw new InvalidOperationException("Invalid keyword save changed applied settings.");
            RecordRevision(PublishRows(root,rows,capture.Checked),false);
            highlightKeywordsEditor.Text="new-keyword";SaveLocalLanguageSettings();
            if(highlightRevision<=appliedRevision||initialHighlightEnabled||initialHighlightColor!="pink"||!File.ReadAllText(initialFile).Contains("highlightKeywordsGbk=\""+Bridge.HexDraft("new-keyword")+"\""))throw new InvalidOperationException("Saved keyword changes were not published.");
            long beforeOversize=highlightRevision;var oversized=new System.Text.StringBuilder();for(int i=0;i<256;i++)oversized.Append("term").Append(i).Append('=').Append(new string('词',256)).Append('\n');personalGlossaryEditor.Text=oversized.ToString();
            SaveLocalLanguageSettings();string translated;
            if(highlightRevision!=beforeOversize||!localLanguageStatus.Text.Contains("128 KB")||!GameGlossary.TryTranslateExact("DPS",out translated)||translated!="fixture translation")throw new InvalidOperationException("Oversized personal glossary replaced saved settings.");
            Console.WriteLine("PASS: unsaved/invalid keyword edits cannot interrupt publication; valid saves apply once; oversized personal glossary preserves applied settings");
        } finally {
            GameGlossary.SetPersonalTerms(savedTerms);personalGlossaryEditor.Text=savedEditor;initialHighlightKeywords=savedKeywords;initialHighlightColor=savedColor;initialHighlightEnabled=savedEnabled;highlightRevision=savedRevision;highlightKeywordsEditor.Text=savedKeywords;highlightEnabled.Checked=savedEnabled;highlightColor.SelectedIndex=savedColor=="cyan"?1:savedColor=="pink"?2:savedColor=="green"?3:0;RecordRevision(PublishRows(root,rows,capture.Checked),false);
        }
    }
    void DeliveryFailureFixture(string root) {
        string file=Path.Combine(Bridge.Addon(root),"Initial.lua");long clock=100000,savedAck=lastAcknowledgedPublicationMs;string savedConfirmed=confirmedRevision;
        decimal previousRefresh=refreshSeconds.Value;long previousTransit=deliveryTransitMs;
        string previousIssue=lastPluginIssue;long previousIssueMs=lastPluginIssueMs,previousRetries=feedRetries;
        try {
            fixtureDeliveryClock=delegate{return clock;};lastAcknowledgedPublicationMs=-1;RecordRevision(PublishRows(root,rows,true),false);string held=publishedRevision;
            Action acknowledge=delegate {ObserveGameHeartbeat("CBRETURN|HEARTBEAT|"+held+"|1",DateTime.UtcNow);UpdateHome();};acknowledge();if(!IsSynchronized(DateTime.UtcNow))throw new InvalidOperationException("Fresh publication acknowledgement was not recognized");
            using(var handle=new FileStream(file,FileMode.Open,FileAccess.Read,FileShare.Read)) {string saved=File.ReadAllText(file);PublishQueueStatusIfDue(true);acknowledge();if(!gameReady||IsSynchronized(DateTime.UtcNow)||!DiagnosticSnapshot().PublicationWriteFailed||!homeState.Text.Contains("同步受阻")||File.ReadAllText(file)!=saved||Directory.GetFiles(Path.GetDirectoryName(file),"Initial.lua.*.new").Length!=0)throw new InvalidOperationException("Old readable snapshot hid failed output or leaked partial text");}
            clock+=100000;PublishQueueStatusIfDue(true);acknowledge();if(!gameReady||IsSynchronized(DateTime.UtcNow)||!homeState.Text.Contains("等待同步确认")||!File.ReadAllText(file).Contains("assistantConnected=false"))throw new InvalidOperationException("Replaying an old confirmed revision renewed snapshot delivery");
            string log=Path.Combine(root,"Personal","Logs","mods.txt");
            File.AppendAllText(log,"[game] CBRETURN|FEED_SEND_FAILED\nCBRETURN|REFRESH_RETRY|feed_not_observed\nCBRETURN|UNKNOWN|PRIVATE_DETAIL\n");
            Tick().GetAwaiter().GetResult();
            DiagnosticsSnapshot diagnostic=DiagnosticSnapshot();
            if(diagnostic.Connected||diagnostic.PublicationWriteFailed||diagnostic.ConfirmedSnapshotAgeSeconds!=100||diagnostic.FeedRetries!=previousRetries+1||
                diagnostic.LastPluginIssue!="FEED_SEND_FAILED"||diagnostic.LastPluginIssueAgeSeconds!=0||!homeDetail.Text.Contains("传送数据失败")||
                RuntimeDiagnostics.Serialize(diagnostic).Contains("PRIVATE_DETAIL"))throw new InvalidOperationException("Failed Feed was hidden, misclassified or copied private text into diagnostics");
            clock+=1000;
            held=publishedRevision;acknowledge();PublishQueueStatusIfDue();if(!IsSynchronized(DateTime.UtcNow)||!File.ReadAllText(file).Contains("assistantConnected=true"))throw new InvalidOperationException("A fresh snapshot acknowledgement did not restore two-way sync");
            if(homeDetail.Text.Contains("传送数据失败")||DiagnosticSnapshot().LastPluginIssueAgeSeconds!=1)throw new InvalidOperationException("Recovered connection hid the past failure or left a warning active");
            // Exercise the timer itself; a manual UpdateHome here would mask a
            // one-tick delay on both the failing write and its successful retry.
            using(var handle=new FileStream(file,FileMode.Open,FileAccess.Read,FileShare.Read)) {
                queueStatusPublishPending=true;Tick().GetAwaiter().GetResult();
                if(!publicationWriteFailed||!homeState.Text.Contains("同步受阻"))throw new InvalidOperationException("Home missed the current tick's write failure");
            }
            Tick().GetAwaiter().GetResult();
            if(!IsSynchronized(DateTime.UtcNow)||homeState.Text.Contains("同步受阻"))throw new InvalidOperationException("Home retained a blocked warning after the successful retry");

            // Seven-second polling, one missed transaction and a slow receipt.
            // The first receipt was six seconds after publication. Replays must
            // not keep the connection alive beyond a single watchdog interval.
            refreshSeconds.Value=7;clock+=1000;PublishQueueStatusIfDue(true);held=publishedRevision;
            clock+=6000;acknowledge();clock+=13000;acknowledge();PublishQueueStatusIfDue(true);
            if(!IsSynchronized(DateTime.UtcNow)||!homeState.Text.Contains("正在同步")||!File.ReadAllText(file).Contains("assistantConnected=true")||
                DiagnosticSnapshot().ConfirmedSnapshotAgeSeconds!=19)throw new InvalidOperationException("Slow delivery was mistaken for a disconnect or a replay reset the publication age");
            clock+=3001;acknowledge();
            if(IsSynchronized(DateTime.UtcNow)||!homeState.Text.Contains("等待同步确认"))throw new InvalidOperationException("Repeated heartbeats renewed an expired delivery window");
            PublishQueueStatusIfDue(true);held=publishedRevision;clock+=18000;acknowledge();
            if(IsSynchronized(DateTime.UtcNow))throw new InvalidOperationException("An already expired first receipt revived stale delivery");
            PublishQueueStatusIfDue(true);held=publishedRevision;clock+=1000;acknowledge();clock+=17001;acknowledge();
            if(IsSynchronized(DateTime.UtcNow))throw new InvalidOperationException("Transit allowance exceeded the measured first receipt delay");
            Console.WriteLine("PASS: readable locked snapshots report blocked output, repeated old receipts keep log liveness only, new delivery restores sync");
        }finally {
            refreshSeconds.Value=previousRefresh;
            lastPluginIssue=previousIssue;lastPluginIssueMs=previousIssueMs;feedRetries=previousRetries;
            fixtureDeliveryClock=null;lastAcknowledgedPublicationMs=savedAck;deliveryTransitMs=previousTransit;confirmedRevision=savedConfirmed;RecordRevision(PublishRows(root,rows,capture.Checked),false);
        }
    }
    void PausedWriteFixture(string root) {
        string file=Path.Combine(Bridge.Addon(root),"Initial.lua"),old=publishedRevision,savedProvider=Provider;
        string alternative=savedProvider=="google"?"mymemory":"google";
        using(var handle=new FileStream(file,FileMode.Open,FileAccess.Read,FileShare.Read)) {
            capture.Checked=false;
            if(!publicationWriteFailed||!providerChoice.Enabled||!start.Enabled||IsActiveRevision(old))
                throw new InvalidOperationException("Blocked pause retained old receipts or disabled provider selection");
            SelectProvider(alternative);
            Tick().GetAwaiter().GetResult();
            if(!publicationWriteFailed||!homeDetail.Text.Contains("重试"))throw new InvalidOperationException("Blocked pause gave no retry guidance");
        }
        Tick().GetAwaiter().GetResult();
        string payload=File.ReadAllText(file);
        if(publicationWriteFailed||!homeState.Text.Contains("已暂停")||!payload.Contains("capture=false")||!payload.Contains("provider=\""+alternative+"\"")||IsActiveRevision(old))
            throw new InvalidOperationException("Released pause kept an error, failed to stop capture or revived old receipts");
        string paused=publishedRevision;SelectProvider(savedProvider);capture.Checked=true;
        if(IsActiveRevision(paused)||IsActiveRevision(old)||!File.ReadAllText(file).Contains("capture=true"))
            throw new InvalidOperationException("Resume retained a pre-resume receipt");
        ObserveGameHeartbeat("CBRETURN|HEARTBEAT|"+publishedRevision+"|1",DateTime.UtcNow);
        if(!IsSynchronized(DateTime.UtcNow))throw new InvalidOperationException("Resume did not accept a fresh receipt");
        lastFailure=BackgroundWarning;UpdateHome();Tick().GetAwaiter().GetResult();
        if(lastFailure==BackgroundWarning||homeState.Text.Contains("还差一步"))throw new InvalidOperationException("A successful tick left a permanent background error");
        Console.WriteLine("PASS: pause during a blocked write invalidates old receipts, enables controls and recovers after release");
    }
    void StatusPublicationFixture(string root) {
        string file=Path.Combine(Bridge.Addon(root),"Initial.lua");
        bool savedReady=gameReady,savedClosing=closing;DateTime savedSeen=lastGameSeenUtc,savedStarted=activeAutomaticStartedUtc;Row savedRow=activeAutomaticRow;
        try {
            if(buffer.Count!=0||!capture.Checked)throw new InvalidOperationException("Status fixture requires an enabled idle helper.");
            activeAutomaticRow=null;activeAutomaticStartedUtc=DateTime.MinValue;RecordRevision(PublishRows(root,rows,true),false);ObserveGameHeartbeat("CBRETURN|HEARTBEAT|"+publishedRevision+"|1",DateTime.UtcNow);
            RecordRevision(PublishRows(root,rows,true),false);string payload=File.ReadAllText(file);
            long stamp=Int64.Parse(Regex.Match(payload,@"publishedAtMs=(\d+)").Groups[1].Value,System.Globalization.CultureInfo.InvariantCulture);
            if(Math.Abs(Bridge.UnixMilliseconds(DateTime.UtcNow)-stamp)>3000||!payload.Contains("assistantConnected=true")||!payload.Contains("processingStartedAtMs=0"))throw new InvalidOperationException("Status publication lost its real timestamp, acknowledgement or idle timer reset.");
            string revision=publishedRevision;nextQueueAgePublishUtc=DateTime.UtcNow.AddSeconds(5);PublishQueueStatusIfDue();
            if(publishedRevision!=revision)throw new InvalidOperationException("Idle heartbeat published before its interval.");
            nextQueueAgePublishUtc=DateTime.UtcNow.AddSeconds(-1);PublishQueueStatusIfDue();
            if(publishedRevision==revision||!File.ReadAllText(file).Contains("assistantConnected=true"))throw new InvalidOperationException("Empty queue stopped the helper heartbeat.");
            lastGameSeenUtc=DateTime.UtcNow.AddSeconds(-36);gameReady=true;PublishQueueStatusIfDue();
            if(!File.ReadAllText(file).Contains("assistantConnected=false"))throw new InvalidOperationException("Stale gameReady survived a missing log heartbeat.");
            lastGameSeenUtc=DateTime.UtcNow.AddSeconds(5);
            if(HasGameConnection(root,true,DateTime.UtcNow))throw new InvalidOperationException("Future game heartbeat confirmed a connection.");
            lastGameSeenUtc=DateTime.UtcNow;
            if(HasGameConnection(root,false,DateTime.UtcNow)||HasGameConnection(root+"-different",true,DateTime.UtcNow))throw new InvalidOperationException("Disabled or different-root helper confirmed a connection.");
            activeAutomaticRow=new Row {automatic=true};activeAutomaticStartedUtc=DateTime.UtcNow.AddSeconds(-7);
            RecordRevision(PublishRows(root,rows,true),false);payload=File.ReadAllText(file);
            long started=Int64.Parse(Regex.Match(payload,@"processingStartedAtMs=(\d+)").Groups[1].Value,System.Globalization.CultureInfo.InvariantCulture);
            if(!payload.Contains("queueState=\"processing\"")||Math.Abs(Bridge.UnixMilliseconds(activeAutomaticStartedUtc)-started)>1)throw new InvalidOperationException("Current processing start did not reach the game.");
            PublishRows(root,rows,false);payload=File.ReadAllText(file);
            if(!payload.Contains("capture=false")||!payload.Contains("queueState=\"paused\"")||!payload.Contains("queueCount=0")||!payload.Contains("assistantConnected=false")||!payload.Contains("processingStartedAtMs=0"))throw new InvalidOperationException("Disabled publication retained live status from its checked UI.");
            closing=true;
            if(HasGameConnection(root,true,DateTime.UtcNow))throw new InvalidOperationException("Closing helper confirmed an active connection.");
            closing=false;activeAutomaticRow=null;activeAutomaticStartedUtc=DateTime.MinValue;
            Bridge.Publish(root,rows,true,true);payload=File.ReadAllText(file);
            if(!payload.Contains("assistantConnected=false"))throw new InvalidOperationException("Unacknowledged publication defaulted to connected.");
            foreach(long invalid in new[]{-1L,Bridge.UnixMilliseconds(DateTime.UtcNow.AddDays(1))}) {
                bool rejected=false;try {Bridge.Publish(root,rows,true,true,queueState:"processing",processingStartedAtMs:invalid);}catch(IOException) {rejected=true;}
                if(!rejected||File.ReadAllText(file)!=payload)throw new InvalidOperationException("Invalid processing time replaced a valid status publication.");
            }
            Bridge.Publish(root,rows,true,true,queueState:"idle",processingStartedAtMs:Bridge.UnixMilliseconds(DateTime.UtcNow.AddSeconds(-4)));
            if(!File.ReadAllText(file).Contains("processingStartedAtMs=0"))throw new InvalidOperationException("Idle serialization retained an old processing timer.");
            Console.WriteLine("PASS: real status timestamps, explicit game acknowledgement, idle five-second heartbeat, stale/future/root/disabled/closing guards, processing start/reset and rejected invalid times; isolated fixture only");
        } finally {
            gameReady=savedReady;closing=savedClosing;lastGameSeenUtc=savedSeen;activeAutomaticRow=savedRow;activeAutomaticStartedUtc=savedStarted;RecordRevision(PublishRows(root,rows,capture.Checked),false);
        }
    }
    static void CheckClockPayload(string payload,bool confirmed,long expectedGameMs=0) {
        if(!payload.Contains("gameClockConfirmed="+(confirmed?"true":"false")))throw new InvalidOperationException("Game-clock publication confirmation differs from the current sample.");
        Match anchor=Regex.Match(payload,@"gamePublishedAtMs=([0-9]+)(?:,|\})");long actual;
        if(!anchor.Success||!Bridge.TryCapturedAt(anchor.Groups[1].Value,out actual)||(!confirmed&&actual!=0)||(confirmed&&(actual<expectedGameMs||actual>expectedGameMs+5000)))throw new InvalidOperationException("Game-clock publication anchor was missing, unsafe, stale or from the wrong clock.");
        Match echo=Regex.Match(payload,@"gameHeartbeatAtMs=([0-9]+)(?:,|\})");
        if(!echo.Success||!Bridge.TryCapturedAt(echo.Groups[1].Value,out actual)||actual!=(confirmed?expectedGameMs:0))
            throw new InvalidOperationException("Snapshot did not echo the exact confirmed game heartbeat, or replayed one while unconfirmed.");
    }
    void ClockPublicationFixture(string log,string root) {
        string file=Path.Combine(Bridge.Addon(root),"Initial.lua"),savedFile=file+".clock-fixture";
        bool savedReady=gameReady,savedClosing=closing,savedCapture=capture.Checked,savedInitializing=initializing,savedQueuePending=queueStatusPublishPending;
        DateTime savedSeen=lastGameSeenUtc,savedSampleReceived=gameClockSampleReceivedUtc,savedNextAge=nextQueueAgePublishUtc;
        string savedRoot=currentRoot,savedConfirmed=confirmedRevision,savedSampleRoot=gameClockSampleRoot,savedSampleRevision=gameClockSampleRevision,savedPublished=publishedRevision;
        long savedSampleMs=gameClockSampleMs;int savedEpoch=captureEpoch,savedSampleEpoch=gameClockSampleEpoch;
        var savedActive=new HashSet<string>(activeRevisions);var savedRevisionOrder=new Queue<string>(revisionOrder);
        try {
            if(buffer.Count!=0||!capture.Checked||currentRoot!=root)throw new InvalidOperationException("Clock fixture requires the enabled idle current root.");
            ClearGameClockSample();gameReady=false;lastGameSeenUtc=DateTime.MinValue;confirmedRevision=null;
            RecordRevision(PublishRows(root,rows,true),true);CheckClockPayload(File.ReadAllText(file),false);
            string firstRevision=publishedRevision;long gameNow=Bridge.UnixMilliseconds(DateTime.UtcNow.AddHours(8));
            File.AppendAllText(log,"CBRETURN|HEARTBEAT|"+firstRevision+"|1|"+gameNow.ToString(System.Globalization.CultureInfo.InvariantCulture)+"\n");
            Tick().GetAwaiter().GetResult();
            if(!gameReady||confirmedRevision!=firstRevision)throw new InvalidOperationException("First current heartbeat did not confirm the game connection.");
            CheckClockPayload(File.ReadAllText(file),true,gameNow);
            nextQueueAgePublishUtc=DateTime.UtcNow.AddSeconds(5);
            gameNow+=5000;
            File.AppendAllText(log,"CBRETURN|HEARTBEAT|"+publishedRevision+"|1|"+gameNow+"\n");
            Tick().GetAwaiter().GetResult();
            CheckClockPayload(File.ReadAllText(file),true,gameNow);
            CheckClockPayload(File.ReadAllText(Path.Combine(Bridge.FeedAddon(root),"Initial.lua")),true,gameNow);
            DateTime lastProbe=gameClockSampleReceivedUtc;
            ObserveGameHeartbeat("CBRETURN|HEARTBEAT|"+publishedRevision+"|1|0",lastProbe.AddSeconds(5));
            if(gameClockSampleMs!=gameNow||gameClockSampleReceivedUtc!=lastProbe)throw new InvalidOperationException("One missing clock reading erased or renewed a healthy probe.");
            ObserveGameHeartbeat("CBRETURN|HEARTBEAT|"+publishedRevision+"|1|0",lastProbe.AddSeconds(11));
            if(gameClockSampleMs!=0)throw new InvalidOperationException("Repeated missing clocks indefinitely reused a stale probe.");
            ObserveGameHeartbeat("CBRETURN|HEARTBEAT|"+publishedRevision+"|1|"+gameNow,DateTime.UtcNow);
            long anchor;DateTime now=DateTime.UtcNow;
            if(!TryGamePublicationClock(root,true,now,out anchor)||anchor<gameNow||anchor>gameNow+5000||!File.ReadAllText(file).Contains("assistantConnected=true"))throw new InvalidOperationException("An eight-hour game-clock difference prevented a normal confirmed connection.");
            gameClockSampleReceivedUtc=DateTime.UtcNow.AddSeconds(-36);lastGameSeenUtc=DateTime.UtcNow;RecordRevision(PublishRows(root,rows,true),false);CheckClockPayload(File.ReadAllText(file),false);
            ObserveGameHeartbeat("CBRETURN|HEARTBEAT|"+firstRevision+"|1|"+gameNow,DateTime.UtcNow);
            string currentSampleRevision=gameClockSampleRevision;
            ObserveGameHeartbeat("CBRETURN|HEARTBEAT|oldClockRevision|1|"+(gameNow+1000000),DateTime.UtcNow);
            if(gameClockSampleRevision!=currentSampleRevision||gameClockSampleMs!=gameNow)throw new InvalidOperationException("Old revision replaced the current clock sample.");
            ClearGameClockSample();ObserveGameHeartbeat("CBRETURN|HEARTBEAT|oldClockRevision|1|"+gameNow,DateTime.UtcNow);RecordRevision(PublishRows(root,rows,true),false);CheckClockPayload(File.ReadAllText(file),false);
            ObserveGameHeartbeat("CBRETURN|HEARTBEAT|"+firstRevision+"|1|"+gameNow,DateTime.UtcNow);gameClockSampleEpoch=captureEpoch-1;RecordRevision(PublishRows(root,rows,true),false);CheckClockPayload(File.ReadAllText(file),false);
            ObserveGameHeartbeat("CBRETURN|HEARTBEAT|"+firstRevision+"|1|"+gameNow,DateTime.UtcNow);gameClockSampleRoot=root+"-old";RecordRevision(PublishRows(root,rows,true),false);CheckClockPayload(File.ReadAllText(file),false);
            ObserveGameHeartbeat("CBRETURN|HEARTBEAT|"+firstRevision+"|1|"+gameNow,DateTime.UtcNow);currentRoot=root+"-switched";
            if(TryGamePublicationClock(root,true,DateTime.UtcNow,out anchor)||TryGamePublicationClock(currentRoot,true,DateTime.UtcNow,out anchor))throw new InvalidOperationException("A root change reused the prior root's clock sample.");currentRoot=root;
            ObserveGameHeartbeat("CBRETURN|HEARTBEAT|"+firstRevision+"|1|"+gameNow,DateTime.UtcNow);gameClockSampleReceivedUtc=DateTime.UtcNow.AddSeconds(5);lastGameSeenUtc=DateTime.UtcNow;RecordRevision(PublishRows(root,rows,true),false);CheckClockPayload(File.ReadAllText(file),false);
            ObserveGameHeartbeat("CBRETURN|HEARTBEAT|"+firstRevision+"|1|"+gameNow,DateTime.UtcNow);gameReady=false;RecordRevision(PublishRows(root,rows,true),false);CheckClockPayload(File.ReadAllText(file),false);
            ObserveGameHeartbeat("CBRETURN|HEARTBEAT|"+firstRevision+"|1|"+gameNow,DateTime.UtcNow);RecordRevision(PublishRows(root,rows,false),false);CheckClockPayload(File.ReadAllText(file),false);
            initializing=true;capture.Checked=false;ObserveGameHeartbeat("CBRETURN|HEARTBEAT|"+firstRevision+"|1|"+gameNow,DateTime.UtcNow);
            if(gameClockSampleMs!=0||gameClockSampleEpoch!=-1)throw new InvalidOperationException("Paused capture accepted or retained a clock sample.");
            capture.Checked=true;initializing=savedInitializing;
            ObserveGameHeartbeat("CBRETURN|HEARTBEAT|"+firstRevision+"|1|"+gameNow,DateTime.UtcNow);RecordRevision("clockResetRevision",true);
            if(gameClockSampleMs!=0||gameClockSampleEpoch!=-1)throw new InvalidOperationException("Capture revision reset retained an old clock sample.");
            long retryGameNow=Bridge.UnixMilliseconds(DateTime.UtcNow.AddHours(8));ObserveGameHeartbeat("CBRETURN|HEARTBEAT|clockResetRevision|1|"+retryGameNow,DateTime.UtcNow);
            if(!TryGamePublicationClock(root,true,DateTime.UtcNow,out anchor))throw new InvalidOperationException("Retry fixture did not acquire a current game clock.");
            string beforeFailure=publishedRevision;File.Move(file,savedFile);Directory.CreateDirectory(file);
            try {PublishQueueStatusIfDue(true);if(publishedRevision!=beforeFailure||!queueStatusPublishPending)throw new InvalidOperationException("Failed status publication committed its clock confirmation or lost retry state.");}
            finally {Directory.Delete(file);File.Move(savedFile,file);}
            gameClockSampleReceivedUtc=DateTime.UtcNow.AddSeconds(-36);lastGameSeenUtc=DateTime.UtcNow;PublishQueueStatusIfDue(true);
            if(publishedRevision==beforeFailure||queueStatusPublishPending)throw new InvalidOperationException("Clock publication did not recover after a local write failure.");CheckClockPayload(File.ReadAllText(file),false);
            Console.WriteLine("PASS: first heartbeat calibrates an eight-hour game-clock offset without a timezone; stale/future/root/epoch/revision/paused/disconnected guards and failed-publication retry clear confirmation; isolated fixture only");
        } finally {
            if(Directory.Exists(file))Directory.Delete(file);if(File.Exists(savedFile))File.Move(savedFile,file);
            initializing=true;capture.Checked=savedCapture;initializing=savedInitializing;captureEpoch=savedEpoch;
            gameReady=savedReady;closing=savedClosing;lastGameSeenUtc=savedSeen;currentRoot=savedRoot;confirmedRevision=savedConfirmed;
            gameClockSampleMs=savedSampleMs;gameClockSampleReceivedUtc=savedSampleReceived;gameClockSampleRoot=savedSampleRoot;gameClockSampleRevision=savedSampleRevision;gameClockSampleEpoch=savedSampleEpoch;
            activeRevisions.Clear();foreach(string revision in savedActive)activeRevisions.Add(revision);revisionOrder.Clear();foreach(string revision in savedRevisionOrder)revisionOrder.Enqueue(revision);publishedRevision=savedPublished;
            RecordRevision(PublishRows(root,rows,capture.Checked),false);queueStatusPublishPending=savedQueuePending;nextQueueAgePublishUtc=savedNextAge;
        }
    }
    void OriginalDisplayFixture(string log,string root) {
        var previousRows=new List<Row>(rows);DateTime previousNext=next;bool previousBusy=busy,previousCapture=capture.Checked;
        ServiceStatus previousService=serviceStatus;string previousServiceRoot=serviceStatusRoot,previousFailure=lastFailure;
        long translatedBefore=buffer.Translated,retriesBefore=buffer.Retries,failedBefore=buffer.Failed,displayedBefore=buffer.Displayed;
        string file=Path.Combine(Bridge.Addon(root),"Initial.lua");
        try {
            buffer.ClearQueue();next=DateTime.UtcNow.AddMinutes(3);DateTime cooldown=next;SetBusy(true);
            ReportServiceFailure(new DeepSeekException(429,"ORIGINAL DISPLAY SYNTHETIC WARNING"),Provider,false);
            ServiceStatus warning=serviceStatus;string warningText=lastFailure;
            buffer.Observe(new CaptureEvent{Id="original-display-remote",Channel=77,Row=new Row{original="Untranslated sentinel waiting behind cooldown"}},true);
            string revision=publishedRevision;File.AppendAllText(log,"CBRETURN|SESSION|"+revision+"|"+revision+"-1\n");
            string[] originals={"Foreign system original","NPC foreign original","中文玩家消息。"};int[] channels={-10100,-10003,77};
            for(int i=0;i<originals.Length;i++)File.AppendAllText(log,"CBRETURN|CHAT5|"+revision+"-1|"+(700+i)+"|"+channels[i]+"|"+(1796083200123L+i)+"|"+Bridge.Hex("Fixture")+"|"+Bridge.Hex(originals[i])+"|\n");
            File.AppendAllText(log,"CBRETURN|CHAT5|oldRevision-1|900|-10100|1796083200123||"+Bridge.Hex("STALE ORIGINAL MUST NOT APPEAR")+"|\n");
            Tick().GetAwaiter().GetResult();
            if(buffer.Count!=1||buffer.ReadyCount!=0||buffer.Translated!=translatedBefore||buffer.Displayed!=displayedBefore+4||buffer.Retries!=retriesBefore||buffer.Failed!=failedBefore||next!=cooldown||!busy||!Object.ReferenceEquals(serviceStatus,warning)||lastFailure!=warningText)throw new InvalidOperationException("Original display waited for busy/cooldown or changed provider work/failure state.");
            var saved=Bridge.ReadRows(root);int start=saved.Count-originals.Length;
            for(int i=0;i<originals.Length;i++)if(saved[start+i].original!=originals[i]||saved[start+i].chinese!=originals[i]||saved[start+i].channel!=channels[i]||saved[start+i].capturedAtMs!=1796083200123L+i)throw new InvalidOperationException("Unified original publication changed category/text/event time.");
            if(saved.Exists(delegate(Row row) {return row.original=="STALE ORIGINAL MUST NOT APPEAR";}))throw new InvalidOperationException("Old session leaked original messages into the current reader.");
            // The direct Process entry point is also barred from online work.
            Process(new Row{original="English NPC fallback",channel=-10005,automatic=true}).GetAwaiter().GetResult();
            if(buffer.Translated!=translatedBefore||buffer.Retries!=retriesBefore||buffer.Failed!=failedBefore||rows[rows.Count-1].chinese!="English NPC fallback"||!busy)throw new InvalidOperationException("Direct NPC processing reached translation or changed active request state.");
            int beforeFailure=rows.Count;long shown=buffer.Displayed;
            buffer.Observe(new CaptureEvent{Id="original-display-retry",Channel=-10113,Row=new Row{original="Local original retry"}},true);
            string backup=file+".original-fixture";File.Move(file,backup);Directory.CreateDirectory(file);
            try {PublishDisplayRows();if(buffer.ReadyCount!=1||rows.Count!=beforeFailure||buffer.Displayed!=shown||buffer.Retries!=retriesBefore||buffer.Failed!=failedBefore)throw new InvalidOperationException("Failed original publication consumed a row or became a translation failure.");}
            finally {Directory.Delete(file);File.Move(backup,file);}
            FileAttributes originalAttributes=File.GetAttributes(file);File.SetAttributes(file,originalAttributes|FileAttributes.ReadOnly);
            try {PublishDisplayRows();if(buffer.ReadyCount!=1||rows.Count!=beforeFailure||buffer.Displayed!=shown)throw new InvalidOperationException("Read-only original publication did not preserve its retry batch");}
            finally {File.SetAttributes(file,originalAttributes);}
            string retainedId=buffer.ReadyRows()[0].id;PublishDisplayRows();
            if(buffer.ReadyCount!=0||buffer.Displayed!=shown+1||rows.Count!=beforeFailure+1||rows[rows.Count-1].id!=retainedId||Bridge.ReadRows(root).FindAll(delegate(Row row) {return row.id==retainedId;}).Count!=1)throw new InvalidOperationException("Original publication retry lost or duplicated its stable record.");
            capture.Checked=false;int pausedCount=rows.Count;string pausedRevision=publishedRevision;
            File.AppendAllText(log,"CBRETURN|CHAT5|"+pausedRevision+"-1|901|-10100|1796083200123||"+Bridge.Hex("PAUSED ORIGINAL MUST NOT APPEAR")+"|\n");
            Tick().GetAwaiter().GetResult();if(rows.Count!=pausedCount||buffer.ReadyCount!=0||buffer.Count!=0)throw new InvalidOperationException("Paused helper published new original text.");
            Console.WriteLine("PASS: actual App displays system/NPC/Chinese originals during busy/cooldown, preserves provider state and capture order/time, excludes stale/paused sessions, retries local publication atomically; no network");
        } finally {
            buffer.ClearQueue();capture.Checked=previousCapture;next=previousNext;serviceStatus=previousService;serviceStatusRoot=previousServiceRoot;lastFailure=previousFailure;
            rows.Clear();rows.AddRange(previousRows);SetBusy(previousBusy);RecordRevision(PublishRows(root,rows,capture.Checked),false);
        }
    }
    void RecoveryPreferenceFixture(string directory) {
        string preferencePath=Path.Combine(directory,"recovery-preferences-fixture.json");long delayedUntil=DateTime.UtcNow.AddMinutes(2).Ticks;
        var initial=new UiPreferences {Provider=TranslationServices.MyMemoryProvider,RecoveryRetries=new Dictionary<string,RecoveryBackoff>(StringComparer.Ordinal){{"restart-retry-fixture",new RecoveryBackoff{retriesStarted=1,nextRetryUtcTicks=delayedUntil}}}};
        File.WriteAllText(preferencePath,new JavaScriptSerializer().Serialize(initial));
        using(var first=new App(null,false,true,preferencePath)) {
            RecoveryBackoff restored;if(first.currentRoot!=null||first.capture.Checked||first.buffer.Count!=0||first.recoveryRetries.Count!=1||!first.recoveryRetries.TryGetValue("restart-retry-fixture",out restored)||restored.retriesStarted!=1||restored.nextRetryUtcTicks!=delayedUntil)throw new InvalidOperationException("Ordinary helper launch began a game session, queued old rows, or erased retry budget during provider/key initialization.");
            first.SavePreferences();
        }
        UiPreferences saved=new JavaScriptSerializer().Deserialize<UiPreferences>(File.ReadAllText(preferencePath));RecoveryBackoff serialized;
        if(saved.RecoveryRetries==null||!saved.RecoveryRetries.TryGetValue("restart-retry-fixture",out serialized)||serialized.retriesStarted!=1||serialized.nextRetryUtcTicks!=delayedUntil)throw new InvalidOperationException("SavePreferences omitted recovery backoff state.");
        using(var reopened=new App(null,false,true,preferencePath)) {
            RecoveryBackoff restored;if(reopened.recoveryRetries.Count!=1||!reopened.recoveryRetries.TryGetValue("restart-retry-fixture",out restored)||restored.retriesStarted!=1||restored.nextRetryUtcTicks!=delayedUntil||reopened.capture.Checked||reopened.currentRoot!=null||reopened.buffer.Count!=0)throw new InvalidOperationException("Recovery retry budget did not survive an ordinary app reopen without sending old rows.");
        }
        Console.WriteLine("PASS: persisted retry budget survives helper reopen and initial provider/key loading; ordinary launch does not attach or enqueue old history; no network");
    }
    void RecoveryRowsFixture(string root) {
        if(currentRoot!=root||!capture.Checked||busy||buffer.Count!=0||buffer.ReadyCount!=0)throw new InvalidOperationException("Recovery fixture requires an active isolated game root and empty queue.");
        string file=Path.Combine(Bridge.Addon(root),"Initial.lua"),originalPayload=File.ReadAllText(file);var savedRows=new List<Row>();foreach(Row item in rows)savedRows.Add(item.Clone());
        const string linkedText="【物品：恢复测试装备】";string linkedOriginal="Please keep "+linkedText+" safe.";var linkedSpan=new ChatObjectSpan{Start=linkedOriginal.IndexOf(linkedText,StringComparison.Ordinal),Length=linkedText.Length,Color="FF2080FF",ItemId=314159,CapturedWorldMs=1796083200123L,CapturedPlayMs=1796083199000L,HasInteractionMetadata=true};string linkedMetadata=ChatObjects.Encode(linkedOriginal,new[]{linkedSpan});
        var savedRetries=new Dictionary<string,RecoveryBackoff>(StringComparer.Ordinal);foreach(var entry in recoveryRetries)savedRetries[entry.Key]=new RecoveryBackoff{retriesStarted=entry.Value.retriesStarted,nextRetryUtcTicks=entry.Value.nextRetryUtcTicks};
        string savedPublished=publishedRevision,savedConfirmed=confirmedRevision,savedFailure=lastFailure;var savedActive=new HashSet<string>(activeRevisions,StringComparer.Ordinal);var savedOrder=new Queue<string>(revisionOrder);ServiceStatus savedService=serviceStatus;string savedServiceRoot=serviceStatusRoot;
        bool savedGameReady=gameReady;DateTime savedSeen=lastGameSeenUtc,savedNext=next,savedNextRecovery=nextRecoveryScanUtc;int savedEpoch=captureEpoch;long savedReceived=buffer.Received,savedPayloads=buffer.Payloads,savedFiltered=buffer.Filtered,savedChineseSkipped=buffer.ChineseSkipped,savedContentFiltered=buffer.ContentFiltered,savedDropped=buffer.Dropped,savedPaused=buffer.Paused,savedTranslated=buffer.Translated,savedFailed=buffer.Failed,savedRetriesCount=buffer.Retries,savedDisplayed=buffer.Displayed,savedDisplayDropped=buffer.DisplayUpdatesDropped,savedOrderSequence=buffer.OrderSequence;
        try {
            rows.Clear();rows.AddRange(new[]{
                new Row{id="resume-failed-fixture",order=10,channel=77,who="offline fixture",original="A recoverable English fixture sentence.",chinese="A recoverable English fixture sentence.",translationState="failed",sourceId="source-1",session="session-1",automatic=true},
                new Row{id="resume-paused-object-fixture",order=20,channel=2,who="offline fixture",original=linkedOriginal,chinese=linkedOriginal,objects=linkedMetadata,translatedObjects=linkedMetadata,translationState="paused",automatic=true,sourceId="source-2",session="session-2",capturedAtMs=1796083200123L},
                new Row{id="resume-ready-fixture",order=30,channel=77,who="offline fixture",original="Already complete.",chinese="已经完成。",translationState="ready",automatic=true},
                new Row{id="resume-local-fixture",order=40,channel=77,who="offline fixture",original="队伍已经集结。",chinese="队伍已经集结。",translationState="failed",automatic=true},
                new Row{id="resume-drop-fixture",order=50,channel=3021,who="offline fixture",original="A dropped party fixture sentence.",chinese="A dropped party fixture sentence.",translationState="dropped",automatic=true}
            });
            Bridge.Publish(root,rows,true,true,historyLimit:320);
            OptionsChanged();
            if(buffer.Count!=3)throw new InvalidOperationException("Explicit resume did not restore only eligible persisted failed/paused/drop rows into the bounded queue.");
            List<Row> persisted=Bridge.ReadRows(root);Row ready=persisted.Find(delegate(Row item){return item.id=="resume-ready-fixture";});Row local=persisted.Find(delegate(Row item){return item.id=="resume-local-fixture";});
            if(ready==null||ready.translationState!="ready"||local==null||local.translationState!="failed")throw new InvalidOperationException("Recovery downgraded a ready message or queued original-only text.");
            Row objectRow=buffer.TakeMatching(delegate(Row item){return item.id=="resume-paused-object-fixture";});List<ChatObjectSpan> spans;
            if(objectRow==null||objectRow.order!=20||objectRow.original!=linkedOriginal||objectRow.sourceId!="source-2"||objectRow.session!="session-2"||objectRow.capturedAtMs!=1796083200123L||objectRow.objects!=linkedMetadata||!ChatObjects.TryRead(objectRow.original,objectRow.objects,out spans)||spans.Count!=1||spans[0].ItemId!=314159||spans[0].Start!=linkedSpan.Start||spans[0].CapturedPlayMs!=linkedSpan.CapturedPlayMs)throw new InvalidOperationException("Recovery changed the stable message identity/order or clickable item-link metadata.");
            int before=buffer.Count;if(RecoverPersistedRows(true,false)!=0||buffer.Count!=before)throw new InvalidOperationException("Repeated explicit resume duplicated already queued message IDs.");
            Row cached=buffer.TakeMatching(delegate(Row item){return item.id=="resume-failed-fixture";});if(cached==null)throw new InvalidOperationException("Recovered failed row was not found by stable identity.");
            translationCache.Store(Provider,cached.original,"离线缓存译文");Process(cached).GetAwaiter().GetResult();if(rows.Find(delegate(Row item){return item.id==cached.id;}).translationState!="ready")throw new InvalidOperationException("An offline cached recovery did not complete normally.");

            var failure=new Row{id="recovery-backoff-fixture",order=60,channel=77,who="offline fixture",original="Synthetic final failure sentence.",chinese="Synthetic final failure sentence.",translationState="pending",automatic=true,attempts=2};rows.Add(failure);Bridge.Publish(root,rows,true,true,historyLimit:320);
            ProcessFailure(failure,captureEpoch,root,new IOException("OFFLINE SYNTHETIC FAILURE"));RecoveryBackoff state;
            if(!recoveryRetries.TryGetValue(failure.id,out state)||state.retriesStarted!=0||state.nextRetryUtcTicks<DateTime.UtcNow.AddSeconds(25).Ticks||Bridge.ReadRows(root).Find(delegate(Row item){return item.id==failure.id;}).translationState!="failed")throw new InvalidOperationException("Final failure was not durably stored with the first bounded backoff.");
            if(RecoverPersistedRows(false,false,true)!=0||RecoverPersistedRows(true,false,true)!=1||!recoveryRetries.TryGetValue(failure.id,out state)||state.retriesStarted!=0)throw new InvalidOperationException("Automatic recovery ignored the scheduled delay, explicit resume failed to bypass it, or queueing incorrectly consumed a retry cycle.");
            Row retry=buffer.TakeMatching(delegate(Row item){return item.id==failure.id;});retry.attempts=2;StartRecoveryAttempt(retry);ProcessFailure(retry,captureEpoch,root,new IOException("OFFLINE SYNTHETIC FAILURE"));
            if(!recoveryRetries.TryGetValue(failure.id,out state)||state.retriesStarted!=1||state.nextRetryUtcTicks<DateTime.UtcNow.AddSeconds(115).Ticks)throw new InvalidOperationException("Second recovery cycle did not apply the longer backoff.");
            if(RecoverPersistedRows(false,false,true)!=0)throw new InvalidOperationException("Automatic recovery ignored the longer second-cycle backoff.");state.nextRetryUtcTicks=DateTime.UtcNow.AddSeconds(-1).Ticks;if(RecoverPersistedRows(false,false,true)!=1||!recoveryRetries.TryGetValue(failure.id,out state)||state.retriesStarted!=1)throw new InvalidOperationException("Second bounded recovery cycle did not start after its persisted delay.");
            retry=buffer.TakeMatching(delegate(Row item){return item.id==failure.id;});retry.attempts=2;StartRecoveryAttempt(retry);if(!recoveryRetries.TryGetValue(failure.id,out state)||state.retriesStarted!=2)throw new InvalidOperationException("A retry cycle was not recorded at the start of actual processing.");ProcessFailure(retry,captureEpoch,root,new IOException("OFFLINE SYNTHETIC FAILURE"));
            if(!recoveryRetries.TryGetValue(failure.id,out state)||state.retriesStarted!=2||state.nextRetryUtcTicks!=0||RecoverPersistedRows(false,false,true)!=0||RecoverPersistedRows(true,false,false)!=0)throw new InvalidOperationException("Manual or automatic recovery exceeded the persistent two-cycle cap.");
        }finally {
            buffer.ClearQueue();buffer.Received=savedReceived;buffer.Payloads=savedPayloads;buffer.Filtered=savedFiltered;buffer.ChineseSkipped=savedChineseSkipped;buffer.ContentFiltered=savedContentFiltered;buffer.Dropped=savedDropped;buffer.Paused=savedPaused;buffer.Translated=savedTranslated;buffer.Failed=savedFailed;buffer.Retries=savedRetriesCount;buffer.Displayed=savedDisplayed;buffer.DisplayUpdatesDropped=savedDisplayDropped;buffer.OrderSequence=savedOrderSequence;
            rows.Clear();rows.AddRange(savedRows);recoveryRetries.Clear();foreach(var entry in savedRetries)recoveryRetries[entry.Key]=entry.Value;serviceStatus=savedService;serviceStatusRoot=savedServiceRoot;lastFailure=savedFailure;next=savedNext;nextRecoveryScanUtc=savedNextRecovery;gameReady=savedGameReady;lastGameSeenUtc=savedSeen;captureEpoch=savedEpoch;publishedRevision=savedPublished;confirmedRevision=savedConfirmed;activeRevisions.Clear();foreach(string revision in savedActive)activeRevisions.Add(revision);revisionOrder.Clear();foreach(string revision in savedOrder)revisionOrder.Enqueue(revision);File.WriteAllText(file,originalPayload);translationCache.Clear();
        }
        Console.WriteLine("PASS: explicit resume recovers persisted failed/paused/dropped rows in order, preserves clickable item metadata and ready state, avoids duplicate IDs, and applies persistent 30/120 second retry backoff capped at two automatic cycles; no network");
    }
    void CaptureSessionFixture(string parentRoot) {
        string root=Path.Combine(parentRoot,"capture-session-root"),other=Path.Combine(parentRoot,"capture-session-other");
        foreach(string directory in new[]{root,other}) {Directory.CreateDirectory(Path.Combine(directory,"bin"));Directory.CreateDirectory(Path.Combine(directory,"data"));Directory.CreateDirectory(Path.Combine(directory,"Personal","Logs"));File.WriteAllText(Path.Combine(directory,"bin","AOgame.exe"),"INERT CAPTURE SESSION FIXTURE");File.WriteAllText(Path.Combine(directory,"Personal","Logs","mods.txt"),"");}
        string log=Path.Combine(root,"Personal","Logs","mods.txt"),persistentSession=null;
        Func<string,int,string> chat=delegate(string session,int sequence) {return "CBRETURN|CHAT5|"+session+"|"+sequence+"|-10003|1796083200123||"+Bridge.Hex("Offline capture session original")+"|\n";};
        var savedTerms=GameGlossary.GetPersonalTerms();
        try {
            using(var app=new App(null,false,true)) {
                app.SetCandidates(new[]{root});app.AttachRoot(root);
                string startupRevision=app.publishedRevision;persistentSession=startupRevision+"-41";
                File.AppendAllText(log,"CBRETURN|CAPTURE_READY|"+persistentSession+"\n"+chat(persistentSession,1));app.Tick().GetAwaiter().GetResult();
                if(app.buffer.Received!=1||!app.gameReady)throw new InvalidOperationException("Capture startup did not bind its complete live session.");
                for(int i=0;i<150;i++) {string revision="capturePublication"+i;app.RecordRevision(revision,false);app.ObserveGameHeartbeat("CBRETURN|HEARTBEAT|"+revision+"|1",DateTime.UtcNow);}
                if(app.IsActiveRevision(startupRevision)||app.confirmedRevision==startupRevision)throw new InvalidOperationException("Long-lived Capture fixture did not age its startup prefix out of every publication acceptance path.");
                File.AppendAllText(log,chat(persistentSession,2)+chat(persistentSession,2));app.Tick().GetAwaiter().GetResult();
                if(app.buffer.Received!=2||app.activeCaptureSession!=persistentSession||app.buffer.Displayed!=2)throw new InvalidOperationException("A durable Capture session expired after 150 publications, duplicated a source event or lost original display.");
                foreach(string invalid in new[]{"CBRETURN|SESSION|"+startupRevision+"|unknownCapture-7","CBRETURN|SESSION|"+app.publishedRevision+"|invalid-0","CBRETURN|SESSION|"+app.publishedRevision+"|invalid-100000001","CBRETURN|SESSION|"+app.publishedRevision+"|invalid-1|extra","CBRETURN|CAPTURE_READY|"+startupRevision+"-42"})app.ObserveCaptureSession(invalid,DateTime.UtcNow);
                if(app.activeCaptureSession!=persistentSession)throw new InvalidOperationException("Stale-run or malformed session binding replaced the active Capture VM.");
                string firstSession=persistentSession;persistentSession=app.publishedRevision+"-42";
                File.AppendAllText(log,"CBRETURN|SESSION|"+app.publishedRevision+"|"+persistentSession+"\n"+chat(firstSession,3)+chat(persistentSession,1));app.Tick().GetAwaiter().GetResult();
                app.ObserveCaptureSession("CBRETURN|SESSION|"+app.publishedRevision+"|"+firstSession,DateTime.UtcNow);
                if(app.buffer.Received!=3||app.activeCaptureSession!=persistentSession||app.CaptureBelongsToCurrentRun(new CaptureEvent{Id=firstSession+":4"}))throw new InvalidOperationException("Capture VM replacement accepted or rolled back to a retired generation.");
                string prePauseRevision=app.publishedRevision;app.capture.Checked=false;app.capture.Checked=true;
                app.ObserveGameHeartbeat("CBRETURN|HEARTBEAT|"+app.publishedRevision+"|1",DateTime.UtcNow);
                File.AppendAllText(log,chat(persistentSession,999));app.Tick().GetAwaiter().GetResult();
                if(app.buffer.Received!=3)throw new InvalidOperationException("Pause/resume accepted Capture before a fresh session binding.");
                app.ObserveCaptureSession("CBRETURN|SESSION|"+prePauseRevision+"|"+persistentSession,DateTime.UtcNow);
                if(app.activeCaptureEpoch==app.captureEpoch)throw new InvalidOperationException("A prior-epoch SESSION receipt revalidated paused capture.");
                File.AppendAllText(log,"CBRETURN|SESSION|"+app.publishedRevision+"|"+persistentSession+"\n"+chat(persistentSession,2)+chat(persistentSession,1));app.Tick().GetAwaiter().GetResult();
                if(app.buffer.Received!=4||app.activeCaptureEpoch!=app.captureEpoch)throw new InvalidOperationException("Pause/resume failed to rebind the same durable Capture VM or lost source deduplication.");
                string preAttachRevision=app.publishedRevision;app.AttachRoot(root);
                app.ObserveGameHeartbeat("CBRETURN|HEARTBEAT|"+app.publishedRevision+"|1",DateTime.UtcNow);
                if(app.CaptureBelongsToCurrentRun(new CaptureEvent{Id=persistentSession+":3"}))throw new InvalidOperationException("Same-root attachment reused a prior session binding before confirmation.");
                app.ObserveCaptureSession("CBRETURN|SESSION|"+preAttachRevision+"|"+persistentSession,DateTime.UtcNow);
                if(app.activeCaptureEpoch==app.captureEpoch)throw new InvalidOperationException("Same-root attachment accepted an old-run receipt.");
                File.AppendAllText(log,"CBRETURN|SESSION|"+app.publishedRevision+"|"+persistentSession+"\n"+chat(persistentSession,3));app.Tick().GetAwaiter().GetResult();
                if(app.buffer.Received!=5)throw new InvalidOperationException("Same-root attachment could not reconnect the persistent Capture VM.");
                string priorRootRevision=app.publishedRevision;app.AttachRoot(other);
                app.ObserveCaptureSession("CBRETURN|SESSION|"+priorRootRevision+"|"+persistentSession,DateTime.UtcNow);
                app.ObserveCaptureSession("CBRETURN|SESSION|"+app.publishedRevision+"|"+persistentSession,DateTime.UtcNow);
                if(app.CaptureBelongsToCurrentRun(new CaptureEvent{Id=persistentSession+":4"})||app.activeCaptureEpoch==app.captureEpoch)throw new InvalidOperationException("Changing game roots accepted a previous-root Capture identity or receipt.");
                string otherSession=app.publishedRevision+"-1";app.ObserveCaptureSession("CBRETURN|SESSION|"+app.publishedRevision+"|"+otherSession,DateTime.UtcNow);
                if(!app.CaptureBelongsToCurrentRun(new CaptureEvent{Id=otherSession+":1"}))throw new InvalidOperationException("A fresh game-root session was not accepted.");
            }
            // A restarted EXE attaches at EOF and cannot see the VM's original
            // READY. Only its new-run SESSION receipt binds the unchanged VM.
            using(var restarted=new App(null,false,true)) {
                restarted.SetCandidates(new[]{root});restarted.AttachRoot(root);string revision=restarted.publishedRevision;
                restarted.ObserveGameHeartbeat("CBRETURN|HEARTBEAT|"+revision+"|1",DateTime.UtcNow);
                if(restarted.CaptureBelongsToCurrentRun(new CaptureEvent{Id=persistentSession+":4"}))throw new InvalidOperationException("A new EXE trusted an unbound Capture prefix.");
                File.AppendAllText(log,"CBRETURN|SESSION|"+revision+"|"+persistentSession+"\n"+chat(persistentSession,4));restarted.Tick().GetAwaiter().GetResult();
                if(restarted.buffer.Received!=1||restarted.buffer.Displayed!=1||restarted.activeCaptureSession!=persistentSession)throw new InvalidOperationException("EXE restart failed to bind an already-running Capture VM without its original READY.");
                for(int i=0;i<150;i++)restarted.ObserveCaptureSession("CBRETURN|SESSION|"+restarted.publishedRevision+"|"+persistentSession,DateTime.UtcNow);
                if(restarted.retiredCaptureSessions.Count!=0||restarted.retiredCaptureSessionOrder.Count!=0)throw new InvalidOperationException("Repeated bindings leaked retired-session storage.");
                for(int i=1;i<=150;i++)restarted.ObserveCaptureSession("CBRETURN|SESSION|"+restarted.publishedRevision+"|boundedCapture-"+i,DateTime.UtcNow);
                if(restarted.retiredCaptureSessions.Count!=128||restarted.retiredCaptureSessionOrder.Count!=128)throw new InvalidOperationException("Capture retirement storage was not bounded.");
            }
        }finally {GameGlossary.SetPersonalTerms(savedTerms);}
        Console.WriteLine("PASS: persistent Capture identity survives 150 publications with advancing heartbeats, exact-session source dedupe, safe bounded receipts, retired-generation rejection, fresh pause/attachment/root binding, and EXE restart without Capture reload; synthetic original-only logs, no network");
    }
    public void CaptureFixture(string file) {
        Theme.RunPaintTests();
        string temporary=Path.Combine(Path.GetTempPath(),"lb-modern-ui-"+Guid.NewGuid().ToString("N"));
        try {
            Directory.CreateDirectory(Path.Combine(temporary,"bin"));Directory.CreateDirectory(Path.Combine(temporary,"data"));File.WriteAllText(Path.Combine(temporary,"bin","AOgame.exe"),"INERT UI FIXTURE");SetCandidates(new[]{temporary});Show();ReflowReading();Application.DoEvents();CaptureImage(file);
            if(capture.Checked||currentRoot!=null||Directory.Exists(Bridge.Addon(temporary)))throw new InvalidOperationException("Opening UI must not install or capture.");
            if(!draftInput.ReadOnly||draftTranslate.Parent!=null||draftOnly.Parent!=null||draftLanguage.Parent!=null||fontSize.Parent!=null||tabs.TabPages.Count!=4||tabs.TabPages[0].Text!="运行状态"||tabs.TabPages[1].Text!="服务设置"||tabs.TabPages[2].Text!="使用帮助"||tabs.TabPages[3].Text!="关于项目"||runtimeDetails.Visible)throw new InvalidOperationException("EXE must remain a slim background helper with game-only reading/input and collapsed recovery.");
            long preservedRevision=settingsRevision;for(int i=0;i<tabs.TabPages.Count;i++)tabs.SelectedIndex=i;tabs.SelectedIndex=0;if(settingsRevision!=preservedRevision)throw new InvalidOperationException("Navigation overwrote game-owned reading preferences.");
            if(Provider!=TranslationServices.DefaultProvider||keyArea.Visible)throw new InvalidOperationException("Free translation must be the no-key default.");
            draftLanguage.SelectedIndex=1;draftInput.Text="12345";DraftToGame(false).GetAwaiter().GetResult();
            if(currentRoot!=null||draftPreview.Text!="12345"||!draftCopy.Enabled||CopyableDraft()!="12345"||draftFill.Enabled)throw new Exception("Standalone translate/copy required a game connection.");draftLanguage.SelectedIndex=0;draftPreview.Clear();UpdateDraftControls();
            ShowServiceSettings();foreach(string provider in TranslationServices.ProviderIds) {SelectProvider(provider);Application.DoEvents();if(Provider!=provider||keyArea.Visible!=TranslationServices.RequiresKey(provider)||providerHint.Text!=TranslationServices.Description(provider))throw new InvalidOperationException("Provider selection lost its description or key visibility.");}
            SelectProvider(TranslationServices.DeepSeekProvider);tabs.SelectedIndex=0;start.PerformClick();if(Directory.Exists(Bridge.Addon(temporary))||tabs.SelectedIndex!=1)throw new InvalidOperationException("DeepSeek missing key must open service settings without installing or capturing.");
            next=DateTime.UtcNow.AddSeconds(46);SelectProvider(TranslationServices.DefaultProvider);if(next!=DateTime.MinValue)throw new InvalidOperationException("Changing service kept another provider cooldown.");tabs.SelectedIndex=0;start.PerformClick();Application.DoEvents();
            if(!capture.Checked||!auto.Checked||gameReady||currentRoot!=temporary)throw new InvalidOperationException("One-click start did not install and wait for game.");
            tabs.SelectedIndex=0;string directory=Path.GetDirectoryName(Path.GetFullPath(file)),stem=Path.GetFileNameWithoutExtension(file);CaptureImage(Path.Combine(directory,stem+"-installed.png"));
            string log=Path.Combine(temporary,"Personal","Logs","mods.txt");Directory.CreateDirectory(Path.GetDirectoryName(log));File.WriteAllText(log,"CBRETURN|CAPTURE_READY|oldRevision-1\n");Tick().GetAwaiter().GetResult();if(gameReady)throw new InvalidOperationException("Old game session reported ready.");
            File.AppendAllText(log,"CBRETURN|CAPTURE_READY|"+publishedRevision+"-1\n");Tick().GetAwaiter().GetResult();if(!gameReady)throw new InvalidOperationException("Current game session not detected.");
            UpdateHome();CaptureImage(Path.Combine(directory,stem+"-ready.png"));
            CaptureSessionFixture(temporary);RecoveryPreferenceFixture(directory);RecoveryRowsFixture(temporary);
            File.AppendAllText(log,"CBRETURN|CHAT2|oldRevision-1|1|2||68656C6C6F\n");Tick().GetAwaiter().GetResult();if(buffer.Received!=0)throw new InvalidOperationException("Legacy in-memory addon entered current translation queue.");
            lastGameSeenUtc=DateTime.UtcNow.AddSeconds(-40);Tick().GetAwaiter().GetResult();if(gameReady)throw new InvalidOperationException("Stale connection did not expire.");
            string loadedRevision=publishedRevision;File.AppendAllText(log,"CBRETURN|HEARTBEAT|"+loadedRevision+"|1\n");Tick().GetAwaiter().GetResult();if(!gameReady||confirmedRevision!=loadedRevision)throw new InvalidOperationException("Fixture must acknowledge the loaded revision before aging the publication window.");for(int i=0;i<130;i++)RecordRevision("fixture"+i,false);File.AppendAllText(log,"CBRETURN|HEARTBEAT|"+loadedRevision+"|1\n");Tick().GetAwaiter().GetResult();if(!gameReady)throw new InvalidOperationException("Confirmed game revision expired during extended reading.");
            StatusPublicationFixture(temporary);DeliveryFailureFixture(temporary);PausedWriteFixture(temporary);ClockPublicationFixture(log,temporary);
            next=DateTime.UtcNow.AddSeconds(46);DateTime cooldown=next;long translatedBefore=buffer.Translated;
            buffer.Observe(new CaptureEvent {Id="cooldown-remote",Channel=2,Row=new Row {original="An untranslated quest sentence"}},true);buffer.Observe(new CaptureEvent {Id="cooldown-local",Channel=2,Row=new Row {original="DPS"}},true);
            Tick().GetAwaiter().GetResult();if(buffer.Translated!=translatedBefore+1||buffer.Count!=1||next!=cooldown)throw new InvalidOperationException("Local glossary blocked by cooldown or reset remote rate limit.");buffer.ClearQueue();
            CacheFixture();ObjectFixture(log,temporary);OriginalDisplayFixture(log,temporary);buffer.ClearQueue();AllChannelFixture(log,temporary);LocalLanguageFixture(temporary);DiagnosticsFixture(directory);ReaderToolsFixture(temporary);ReaderClipboardFixture(temporary);ReaderWindowFixture(directory);
            long olderOrder=++buffer.OrderSequence,newerOrder=++buffer.OrderSequence;
            Process(new Row {original="DPS",channel=77,automatic=true,order=newerOrder}).GetAwaiter().GetResult();
            Process(new Row {original="хил",channel=-2,automatic=true,order=olderOrder}).GetAwaiter().GetResult();
            if(rows.Count<2||rows[rows.Count-2].order!=olderOrder||rows[rows.Count-1].order!=newerOrder||rows[rows.Count-2].channel!=-2||rows[rows.Count-1].channel!=77)throw new InvalidOperationException("Completion order replaced original chat order or channel.");
            var orderedHistory=Bridge.ReadRows(temporary);if(orderedHistory.Count!=rows.Count||orderedHistory[orderedHistory.Count-2].id!=rows[rows.Count-2].id||orderedHistory[orderedHistory.Count-1].id!=rows[rows.Count-1].id)throw new InvalidOperationException("Ordered history lost stable message identifiers.");
            string fixtureData=Path.Combine(Bridge.Addon(temporary),"Initial.lua"),savedData=fixtureData+".retry-fixture";int beforeFailedPublish=rows.Count;long beforeFailedTranslated=buffer.Translated;
            var retryRow=new Row {original="DPS",channel=77,automatic=true,order=++buffer.OrderSequence};
            File.Move(fixtureData,savedData);Directory.CreateDirectory(fixtureData);
            var statusBeforeWriteFailure=serviceStatus;
            long retriesBeforeWriteFailure=buffer.Retries;
            try {
                Process(retryRow).GetAwaiter().GetResult();
                for(int attempt=0;attempt<3;attempt++)Tick().GetAwaiter().GetResult();
                if(rows.Count!=beforeFailedPublish||buffer.Translated!=beforeFailedTranslated||buffer.Count!=0||buffer.ReadyCount!=1)throw new InvalidOperationException("Failed publish committed or lost a chat row.");
                if(serviceStatus!=statusBeforeWriteFailure||buffer.Retries!=retriesBeforeWriteFailure||!publicationWriteFailed||retryRow.translationState!="ready")
                    throw new InvalidOperationException("A local snapshot write failure was blamed on the provider or discarded a completed translation.");
            }
            finally {Directory.Delete(fixtureData);File.Move(savedData,fixtureData);}
            string retryId=retryRow.id;if(String.IsNullOrEmpty(retryId))throw new InvalidOperationException("A direct processing row has no stable identity before publication retry.");
            Tick().GetAwaiter().GetResult();
            if(rows.Count!=beforeFailedPublish+1||buffer.Translated!=beforeFailedTranslated+1||buffer.Count!=0||buffer.ReadyCount!=0||publicationWriteFailed||Bridge.ReadRows(temporary).FindAll(delegate(Row candidate) {return candidate.id==retryId&&candidate.chinese==retryRow.chinese&&candidate.translationState=="ready";}).Count!=1)throw new InvalidOperationException("Publish retry duplicated a message or changed its stable id or translation.");
            CaptureImage(Path.Combine(directory,stem+"-connected.png"));
            ShowRecovery();draftInput.Text="大家好，队伍还有位置吗？";QueueDraft("Привет! В группе ещё есть место?");string draftId=pendingDraft.Id;string draftFile=Path.Combine(Bridge.Addon(temporary),"Initial.lua");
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
            ShowServiceSettings();ReflowReading();Application.DoEvents();CaptureImage(Path.Combine(directory,stem+"-settings.png"));
            if(CanPublishAutomatic(captureEpoch,-10003)||CanPublishAutomatic(captureEpoch,-10004)||CanPublishAutomatic(captureEpoch,-10005)||CanPublishAutomatic(captureEpoch,-10006)||!CanPublishAutomatic(captureEpoch,-2)||!CanPublishAutomatic(captureEpoch,98765))throw new InvalidOperationException("Original-only NPC entered player translation eligibility or a dynamic player channel was blocked.");
            var oldPreferences=new JavaScriptSerializer().Deserialize<UiPreferences>("{\"NpcOnly\":true,\"ReadingFontSize\":22,\"Provider\":\"google\"}");if(oldPreferences.ReadingFontSize!=22||oldPreferences.Provider!="google")throw new InvalidOperationException("Legacy NPC preference prevented migration of other choices.");
            runtimeDetails.Visible=false;detailsToggle.Text="展开故障排查";tabs.SelectedIndex=2;ReflowReading();Application.DoEvents();CaptureImage(Path.Combine(directory,stem+"-help.png"));
            Func<Control,SoftButton> findFaq=null;findFaq=delegate(Control parent) {foreach(Control child in parent.Controls) {var button=child as SoftButton;if(button!=null&&button.AccessibleName=="常见问题")return button;var found=findFaq(child);if(found!=null)return found;}return null;};
            SoftButton faqToggle=findFaq(tabs.TabPages[2]);if(faqToggle==null)throw new InvalidOperationException("Upgrade FAQ toggle missing.");faqToggle.PerformClick();CaptureImage(Path.Combine(directory,stem+"-help-upgrade.png"),true);faqToggle.PerformClick();
            tabs.SelectedIndex=3;ReflowReading();Application.DoEvents();
            if(aboutHistory.Parent.Visible||projectLink.Text!=Distribution.ProjectUrl||(string)projectLink.Tag!=Distribution.ProjectUrl||aboutVersion.Text.IndexOf(Distribution.Version,StringComparison.Ordinal)<0)throw new InvalidOperationException("About page lost its project address, current version or collapsed history.");
            CaptureImage(Path.Combine(directory,stem+"-about.png"));
            SoftButton historyToggle=null;foreach(Control control in aboutHistory.Parent.Parent.Controls)if(control is SoftButton&&control.AccessibleName=="历史更新记录")historyToggle=(SoftButton)control;
            if(historyToggle==null)throw new InvalidOperationException("About history toggle missing.");historyToggle.PerformClick();Application.DoEvents();
            if(!aboutHistory.Parent.Visible||historyToggle.Text!="收起历史更新记录")throw new InvalidOperationException("About history could not expand.");CaptureImage(Path.Combine(directory,stem+"-about-history.png"),true);historyToggle.PerformClick();
            if(aboutHistory.Parent.Visible||historyToggle.Text!="展开历史更新记录")throw new InvalidOperationException("About history could not collapse.");
            float appFont=Font.Size;Size appSize=Size;long beforeSettings=settingsRevision;refreshSeconds.Value=5;
            if(settingsRevision!=beforeSettings||fontSize.Value!=22)throw new InvalidOperationException("Connection interval changed the game-owned font revision.");fontSize.Value=26;ShowServiceSettings();ReflowReading();Application.DoEvents();
            string readingData=File.ReadAllText(Path.Combine(Bridge.Addon(temporary),"Initial.lua"));if(Font.Size!=appFont||Size!=appSize||settingsRevision<=beforeSettings||!readingData.Contains("fontSize=26")||!readingData.Contains("refreshSeconds=5"))throw new InvalidOperationException("Reading settings changed EXE or did not reach game.");
            tabs.SelectedIndex=0;Application.DoEvents();int oldEpoch=captureEpoch;activeRequest=new System.Threading.CancellationTokenSource();SetBusy(true);if(!start.Enabled)throw new InvalidOperationException("Pause inaccessible during request.");start.PerformClick();if(capture.Checked||!File.ReadAllText(Path.Combine(Bridge.Addon(temporary),"Initial.lua")).Contains("capture=false,auto=true"))throw new InvalidOperationException("Pause lost reconnect polling.");if(!activeRequest.IsCancellationRequested)throw new InvalidOperationException("Pause did not cancel remaining translation segments.");activeRequest.Dispose();activeRequest=null;
            ProcessFailure(new Row {automatic=true,channel=-2,original="Please translate this service failure fixture sentence."},oldEpoch,temporary,new Exception("STALE FAILURE FIXTURE"));if(lastFailure!=null)throw new InvalidOperationException("Stale failure replaced pause status.");capture.Checked=true;if(CanPublishAutomatic(oldEpoch,-2))throw new InvalidOperationException("Pre-pause request may publish.");
            File.AppendAllText(log,"CBRETURN|HEARTBEAT|"+loadedRevision+"|1\n");Tick().GetAwaiter().GetResult();if(gameReady)throw new InvalidOperationException("Previous epoch restored readiness.");
            ServiceFailureFixture(temporary,Path.Combine(Bridge.Addon(temporary),"Initial.lua"));
            GameProviderSwitchFixture(temporary,log,Path.Combine(Bridge.Addon(temporary),"Initial.lua"));
            capture.Checked=true;ProcessFailure(new Row {automatic=true,channel=-2,original="Please translate this service failure fixture sentence."},captureEpoch,temporary,new DeepSeekException(429,"FIXTURE RATE LIMIT"));if((next-DateTime.UtcNow).TotalSeconds<25)throw new InvalidOperationException("Rate limit not backed off.");buffer.ClearQueue();capture.Checked=false;SetBusy(false);
            foreach(string provider in TranslationServices.ProviderIds) {SelectProvider(provider);Application.DoEvents();ShowServiceSettings();CaptureImage(Path.Combine(directory,stem+"-"+provider+".png"));}SelectProvider(TranslationServices.DefaultProvider);
            Size fullSize=Size;Size=new Size(640,560);tabs.SelectedIndex=0;ReflowReading();Application.DoEvents();CaptureImage(Path.Combine(directory,stem+"-compact.png"));
            Rectangle viewport=tabs.RectangleToScreen(tabs.ClientRectangle),startRect=start.RectangleToScreen(start.ClientRectangle),backgroundRect=background.RectangleToScreen(background.ClientRectangle),stateRect=homeState.RectangleToScreen(homeState.ClientRectangle);
            if(!viewport.Contains(startRect)||!background.Parent.RectangleToScreen(background.Parent.ClientRectangle).Contains(backgroundRect)||!RectangleToScreen(ClientRectangle).Contains(backgroundRect)||viewport.IntersectsWith(backgroundRect)||!viewport.Contains(stateRect)||startRect.IntersectsWith(backgroundRect))throw new InvalidOperationException("Compact home hid or overlapped connection status or primary actions.");
            Size=MinimumSize;tabs.SelectedIndex=3;ReflowReading();Application.DoEvents();CaptureImage(Path.Combine(directory,stem+"-about-compact.png"));
            for(int i=0;i<navigation.Length;i++) {if(!navigation[i].Parent.ClientRectangle.Contains(navigation[i].Bounds))throw new InvalidOperationException("Minimum window clipped navigation.");}
            if(projectLink.Width>projectLink.Parent.ClientSize.Width-projectLink.Parent.Padding.Horizontal)throw new InvalidOperationException("Minimum about window clipped project address.");
            Size=fullSize;tabs.SelectedIndex=2;ReflowReading();Application.DoEvents();
            using(var dialog=new CloseChoiceDialog(true)) {dialog.Show(this);Application.DoEvents();using(var bitmap=new Bitmap(dialog.Width,dialog.Height)) {dialog.DrawToBitmap(bitmap,new Rectangle(Point.Empty,bitmap.Size));bitmap.Save(Path.Combine(directory,stem+"-close.png"),System.Drawing.Imaging.ImageFormat.Png);}dialog.Close();}
            using(var reopened=new App(null,false,true)) {reopened.SetCandidates(new[]{temporary});if(!reopened.uninstall.Enabled||reopened.currentRoot!=null||reopened.capture.Checked)throw new InvalidOperationException("Uninstall requires key or translation startup.");}
            string alternate=Path.Combine(temporary,"second-game");Directory.CreateDirectory(Path.Combine(alternate,"bin"));Directory.CreateDirectory(Path.Combine(alternate,"data"));File.WriteAllText(Path.Combine(alternate,"bin","AOgame.exe"),"INERT UI FIXTURE");
            SetCandidates(new[]{alternate});if(InstalledRoot!=null||uninstall.Enabled)throw new InvalidOperationException("Uninstall points at previously selected game.");
            Bridge.Install(alternate);SetBusy(false);if(InstalledRoot!=alternate||!uninstall.Enabled)throw new InvalidOperationException("Uninstall did not follow selected installed game.");
            SetCandidates(new[]{temporary});if(InstalledRoot!=temporary||!uninstall.Enabled)throw new InvalidOperationException("Uninstall did not return to first game.");
            translationCache.Store(Provider,"Exit cache sentinel","退出缓存哨兵");translationCache.StoreMyMemorySegment("ru","zh-CN","Выход","退出分段哨兵");capture.Checked=true;QueueDraft("Final exit fixture","en");using(var exiting=new System.Threading.CancellationTokenSource()) {activeRequest=exiting;lifetime.ClosePrompt=delegate {return CloseDecision.Exit;};using(var locked=new FileStream(draftFile,FileMode.Open,FileAccess.Read,FileShare.Read)) {Close();if(!exitPublicationPending||IsDisposed||exitRetryTimer==null||!File.ReadAllText(draftFile).Contains("draftGbk"))throw new InvalidOperationException("A locked exit falsely claimed successful draft removal");RetryExitPublication();if(!exitPublicationPending||exitRetriesFinished)throw new InvalidOperationException("Exit stopped retrying a still-locked file");}RetryExitPublication();if(exitPublicationPending||exitRetryCount!=2||!exiting.IsCancellationRequested||!closing||!lifetime.ShutdownCompleted||translationCache.Count!=0||pendingDraft!=null||!File.ReadAllText(draftFile).Contains("capture=false")||File.ReadAllText(draftFile).Contains("draftGbk"))throw new InvalidOperationException("Confirmed exit did not cancel and disable translation.");activeRequest=null;}
            Console.WriteLine("PASS: read-only conversation status, background/cancel preserve timer/request/draft and local translation, tray restoration, confirmed exit cleanup, compact home, about/project links/version and collapsed history, CP936 draft receipts and game compose; free/DeepSeek UI, game font, ordered history, atomic retry, epochs/heartbeat/reconnect and uninstall selection; no live services or real game");
        }finally {if(!IsDisposed)Close();if(Path.GetFullPath(temporary).StartsWith(Path.GetFullPath(Path.GetTempPath()),StringComparison.OrdinalIgnoreCase)&&Path.GetFileName(temporary).StartsWith("lb-modern-ui-",StringComparison.Ordinal)&&Directory.Exists(temporary))Directory.Delete(temporary,true);}
    }
    void CaptureImage(string file,bool atBottom=false) {
        tabs.SelectedTab.AutoScrollPosition=atBottom?new Point(0,tabs.SelectedTab.VerticalScroll.Maximum):Point.Empty;Application.DoEvents();Directory.CreateDirectory(Path.GetDirectoryName(Path.GetFullPath(file)));using(var bitmap=new Bitmap(Width,Height)) {DrawToBitmap(bitmap,new Rectangle(Point.Empty,bitmap.Size));bitmap.Save(file,System.Drawing.Imaging.ImageFormat.Png);}}
}
}
