using System;
using System.Collections.Generic;
using System.Drawing;
using System.Threading;
using System.Windows.Forms;

namespace ChatBridgeReturn {
public enum CloseDecision { Background, Exit, Cancel }

/// <summary>Window lifetime only: hiding never stops or republishes translation.</summary>
public sealed class AppLifetime : IDisposable {
    static readonly Dictionary<Form,AppLifetime> instances=new Dictionary<Form,AppLifetime>();
    readonly Form owner;readonly Func<bool> running;readonly Action shutdown;readonly bool fixture;
    NotifyIcon tray;ContextMenuStrip menu;ToolStripMenuItem trayStatus;Icon trayIcon;
    bool disposed,changing,shutdownCompleted,backgroundNoticeShown;FormWindowState restoreState=FormWindowState.Normal;
    public Func<CloseDecision> ClosePrompt {get;set;}
    public bool IsBackground {get;private set;}
    public bool ShutdownCompleted {get {return shutdownCompleted;}}
    public AppLifetime(Form owner,Icon icon,Func<bool> running,Action shutdown,bool fixture) {
        if(owner==null||icon==null||running==null||shutdown==null)throw new ArgumentNullException();
        this.owner=owner;this.running=running;this.shutdown=shutdown;this.fixture=fixture;
        if(instances.ContainsKey(owner))throw new InvalidOperationException("Window lifetime already attached.");
        instances.Add(owner,this);
        if(!fixture) {
            trayIcon=(Icon)icon.Clone();
            menu=new ContextMenuStrip();trayStatus=new ToolStripMenuItem {Enabled=false};
            var show=new ToolStripMenuItem("显示主界面");show.Click+=delegate {Restore();};
            var exit=new ToolStripMenuItem("退出助手…");exit.Click+=delegate {Restore();owner.Close();};
            menu.Items.Add(trayStatus);menu.Items.Add(new ToolStripSeparator());menu.Items.Add(show);menu.Items.Add(exit);
            menu.Opening+=delegate {RefreshStatus();};
            tray=new NotifyIcon {Icon=trayIcon,ContextMenuStrip=menu,Visible=false};
            tray.DoubleClick+=delegate {Restore();};tray.BalloonTipClicked+=delegate {Restore();};
        }
        owner.FormClosing+=OwnerClosing;owner.Resize+=OwnerResize;owner.Disposed+=OwnerDisposed;RefreshStatus();
    }
    bool IsRunning {get {try {return running();}catch {return false;}}}
    public void RefreshStatus() {
        if(disposed||fixture||tray==null)return;
        bool active=IsRunning;tray.Text=active?"LB 聊天翻译 · 正在运行":"LB 聊天翻译 · 已暂停";
        trayStatus.Text=active?"翻译与交流正在运行":"已暂停 · 打开界面后开始翻译";
    }
    public void MinimizeToTray() {
        if(disposed||shutdownCompleted||IsBackground)return;
        // Keep a recoverable taskbar window if Windows rejects the tray icon.
        if(!fixture)try {RefreshStatus();tray.Visible=true;if(!tray.Visible)throw new InvalidOperationException();}
        catch {
            owner.ShowInTaskbar=true;owner.WindowState=FormWindowState.Normal;owner.Show();
            MessageBox.Show(owner,"暂时无法显示系统托盘图标，已保留主界面。请保持助手运行，翻译和中文交流才会继续。","无法转入后台",MessageBoxButtons.OK,MessageBoxIcon.Information);return;
        }
        changing=true;try {
            if(owner.WindowState!=FormWindowState.Minimized)restoreState=owner.WindowState;
            IsBackground=true;owner.ShowInTaskbar=false;owner.Hide();
        }finally {changing=false;}
        if(!fixture&&!backgroundNoticeShown) {
            backgroundNoticeShown=true;
            try {tray.ShowBalloonTip(4500,"助手已转入后台",IsRunning?"翻译和中文交流继续运行。双击托盘图标可返回主界面。":"助手保持运行，翻译当前已暂停。双击托盘图标后点击开始。",ToolTipIcon.Info);}catch {}
        }
    }
    public void Restore() {
        if(disposed||owner.IsDisposed)return;
        changing=true;try {
            IsBackground=false;owner.ShowInTaskbar=true;owner.Show();
            owner.WindowState=restoreState==FormWindowState.Minimized?FormWindowState.Normal:restoreState;
            owner.Activate();if(tray!=null)tray.Visible=false;
        }finally {changing=false;}
    }
    public static void Restore(Form form) {
        AppLifetime lifetime;if(instances.TryGetValue(form,out lifetime))lifetime.Restore();
        else if(!form.IsDisposed) {form.ShowInTaskbar=true;form.Show();if(form.WindowState==FormWindowState.Minimized)form.WindowState=FormWindowState.Normal;form.Activate();}
    }
    void OwnerResize(object sender,EventArgs e) {
        if(changing||disposed||shutdownCompleted)return;
        if(owner.WindowState==FormWindowState.Minimized)MinimizeToTray();
        else if(!IsBackground)restoreState=owner.WindowState;
    }
    void OwnerClosing(object sender,FormClosingEventArgs e) {if(!e.Cancel)e.Cancel=!TryClose(e.CloseReason);}
    bool TryClose(CloseReason reason) {
        if(shutdownCompleted)return true;
        bool systemExit=reason==CloseReason.WindowsShutDown||reason==CloseReason.TaskManagerClosing;
        CloseDecision choice;
        if(systemExit)choice=CloseDecision.Exit;
        else if(ClosePrompt!=null)choice=ClosePrompt();
        else if(fixture)choice=CloseDecision.Exit;
        else {using(var dialog=new CloseChoiceDialog(IsRunning))choice=dialog.ShowChoice(owner);}
        if(choice==CloseDecision.Background) {MinimizeToTray();return false;}
        if(choice!=CloseDecision.Exit)return false;
        shutdownCompleted=true;shutdown();if(tray!=null)tray.Visible=false;return true;
    }
    public bool TryCloseForTest(CloseReason reason) {
        if(!fixture)throw new InvalidOperationException("Fixture-only lifetime operation.");return TryClose(reason);
    }
    void OwnerDisposed(object sender,EventArgs e) {Dispose();}
    public void Dispose() {
        if(disposed)return;disposed=true;instances.Remove(owner);
        owner.FormClosing-=OwnerClosing;owner.Resize-=OwnerResize;owner.Disposed-=OwnerDisposed;
        if(tray!=null) {tray.Visible=false;tray.Dispose();tray=null;}
        if(menu!=null) {menu.Dispose();menu=null;}if(trayIcon!=null) {trayIcon.Dispose();trayIcon=null;}
    }
    public static void RunTests() {
        int shutdowns=0;bool running=true;
        using(var owner=new Form())using(var lifetime=new AppLifetime(owner,SystemIcons.Application,delegate {return running;},delegate {shutdowns++;},true)) {
            owner.Show();Application.DoEvents();
            lifetime.ClosePrompt=delegate {return CloseDecision.Background;};
            if(lifetime.TryCloseForTest(CloseReason.UserClosing)||shutdowns!=0||!lifetime.IsBackground||owner.Visible||owner.ShowInTaskbar)throw new InvalidOperationException("Background close stopped or retained the main window.");
            Restore(owner);if(!owner.Visible||!owner.ShowInTaskbar||lifetime.IsBackground||shutdowns!=0)throw new InvalidOperationException("Tray restore failed.");
            lifetime.ClosePrompt=delegate {return CloseDecision.Cancel;};
            if(lifetime.TryCloseForTest(CloseReason.UserClosing)||shutdowns!=0||!owner.Visible)throw new InvalidOperationException("Cancel triggered shutdown.");
            lifetime.MinimizeToTray();running=false;lifetime.RefreshStatus();lifetime.Restore();
            lifetime.ClosePrompt=delegate {return CloseDecision.Exit;};
            if(!lifetime.TryCloseForTest(CloseReason.UserClosing)||!lifetime.TryCloseForTest(CloseReason.UserClosing)||shutdowns!=1||!lifetime.ShutdownCompleted)throw new InvalidOperationException("Exit shutdown was lost or duplicated.");
        }
        using(var owner=new Form())using(var lifetime=new AppLifetime(owner,SystemIcons.Application,delegate {return true;},delegate {shutdowns++;},true)) {
            lifetime.ClosePrompt=delegate {throw new InvalidOperationException("System shutdown must not prompt.");};
            if(!lifetime.TryCloseForTest(CloseReason.WindowsShutDown)||shutdowns!=2)throw new InvalidOperationException("System shutdown was blocked.");
        }
        GuiInstance.RunTests();Console.WriteLine("PASS: background/cancel preserve lifetime, restore taskbar, confirmed/system exit cleanup once, same-user GUI single-instance lock; no game/network/system tray operations");
    }
}

sealed class CloseChoiceDialog : Form {
    CloseDecision choice=CloseDecision.Cancel;
    public CloseChoiceDialog(bool running) {
        Text="保持助手运行";Font=new Font("Microsoft YaHei UI",11);AutoScaleMode=AutoScaleMode.Dpi;
        FormBorderStyle=FormBorderStyle.FixedDialog;MinimizeBox=false;MaximizeBox=false;ShowInTaskbar=false;StartPosition=FormStartPosition.CenterParent;
        ClientSize=new Size(660,300);BackColor=Theme.Canvas;ForeColor=Theme.Ink;
        var layout=new TableLayoutPanel {Dock=DockStyle.Fill,ColumnCount=1,RowCount=4,Padding=new Padding(26)};
        layout.ColumnStyles.Add(new ColumnStyle(SizeType.Percent,100));layout.RowStyles.Add(new RowStyle(SizeType.AutoSize));layout.RowStyles.Add(new RowStyle(SizeType.AutoSize));layout.RowStyles.Add(new RowStyle(SizeType.Percent,100));layout.RowStyles.Add(new RowStyle(SizeType.AutoSize));Controls.Add(layout);
        var title=new Label {Text="让翻译和交流继续陪你冒险",Font=new Font(Font.FontFamily,16,FontStyle.Bold),AutoSize=true,Dock=DockStyle.Top,Margin=new Padding(0,0,0,18)};layout.Controls.Add(title,0,0);
        var detail=new Label {Text="需要保持 EXE 助手运行，才能翻译聊天和处理游戏内的中文发言。\n选择后台运行后，主窗口会收起到系统托盘。",AutoSize=true,Dock=DockStyle.Top,Margin=new Padding(0,0,0,10)};layout.Controls.Add(detail,0,1);
        var note=new Label {Text=running?"直接退出将停止新消息翻译，并取消尚未完成的发言。游戏聊天栏中已填入的文字请自行检查。":"翻译当前已暂停。后台运行会保留助手，返回主界面点击开始后即可继续。",ForeColor=Theme.Muted,AutoSize=true,Dock=DockStyle.Top};layout.Controls.Add(note,0,2);
        var actions=new FlowLayoutPanel {AutoSize=true,Dock=DockStyle.Fill,WrapContents=true,Margin=new Padding(0,16,0,0)};
        var background=new SoftButton {Text="后台运行（推荐）",Primary=true,MinimumSize=new Size(210,46)};
        var exit=new SoftButton {Text="退出助手",MinimumSize=new Size(144,46)};var cancel=new SoftButton {Text="取消",MinimumSize=new Size(96,46)};
        background.Click+=delegate {choice=CloseDecision.Background;DialogResult=DialogResult.OK;};exit.Click+=delegate {choice=CloseDecision.Exit;DialogResult=DialogResult.OK;};cancel.Click+=delegate {choice=CloseDecision.Cancel;DialogResult=DialogResult.Cancel;};
        actions.Controls.Add(background);actions.Controls.Add(exit);actions.Controls.Add(cancel);layout.Controls.Add(actions,0,3);AcceptButton=background;CancelButton=cancel;
    }
    public CloseDecision ShowChoice(IWin32Window owner) {ShowDialog(owner);return choice;}
}

/// <summary>Only the interactive GUI is single-instance; test/install CLI stays independent.</summary>
public sealed class GuiInstance : IDisposable {
    readonly Mutex mutex;readonly EventWaitHandle restoreSignal;bool owns,disposed;Form form;System.Windows.Forms.Timer activationTimer;
    public bool IsOwner {get {return owns;}}
    GuiInstance(string scope,bool signal) {
        bool created;mutex=new Mutex(true,"Local\\LB_Allods_ChatBridge.GUI."+scope,out created);
        owns=created;
        if(!owns)try {owns=mutex.WaitOne(0);}catch(AbandonedMutexException) {owns=true;}
        // A named signal survives Hide/ShowInTaskbar and any native HWND
        // recreation. Window broadcasts can miss a hidden, owned main form.
        restoreSignal=new EventWaitHandle(false,EventResetMode.AutoReset,"Local\\LB_Allods_ChatBridge.Restore."+scope);
        if(!owns&&signal)restoreSignal.Set();
    }
    public static GuiInstance Enter() {
        string scope;using(var identity=System.Security.Principal.WindowsIdentity.GetCurrent())scope=identity.User.Value;
        return new GuiInstance(scope,true);
    }
    public void Bind(Form form) {
        if(!owns)throw new InvalidOperationException("Only the primary instance can bind a window.");
        if(this.form!=null)throw new InvalidOperationException("GUI instance window already bound.");
        if(form==null)throw new ArgumentNullException("form");this.form=form;
        // WinForms keeps this UI-thread timer alive while its main form is
        // hidden. Restore therefore runs on the owning thread without using
        // a foreground window handle or a background thread touching controls.
        activationTimer=new System.Windows.Forms.Timer {Interval=200};
        activationTimer.Tick+=delegate {if(!disposed&&!form.IsDisposed&&restoreSignal.WaitOne(0))AppLifetime.Restore(form);};activationTimer.Start();
    }
    public void Dispose() {
        if(disposed)return;disposed=true;
        if(activationTimer!=null) {activationTimer.Stop();activationTimer.Dispose();activationTimer=null;}form=null;restoreSignal.Dispose();
        if(owns) {mutex.ReleaseMutex();owns=false;}mutex.Dispose();
    }
    public static void RunTests() {
        string scope="fixture-"+Guid.NewGuid().ToString("N");bool otherOwned=true;Exception error=null;
        using(var first=new GuiInstance(scope,false))using(var owner=new Form())using(var lifetime=new AppLifetime(owner,SystemIcons.Application,delegate {return false;},delegate {},true)) {
            if(!first.IsOwner)throw new InvalidOperationException("Fresh GUI mutex was not acquired.");
            first.Bind(owner);owner.Show();Application.DoEvents();lifetime.MinimizeToTray();
            if(owner.Visible||owner.ShowInTaskbar||!lifetime.IsBackground)throw new InvalidOperationException("Single-instance restore fixture did not hide the main window.");
            var contender=new Thread(delegate() {try {using(var second=new GuiInstance(scope,true))otherOwned=second.IsOwner;}catch(Exception ex) {error=ex;}});
            contender.Start();contender.Join();if(error!=null)throw error;if(otherOwned)throw new InvalidOperationException("Two GUI processes could own the same mutex.");
            var wait=System.Diagnostics.Stopwatch.StartNew();
            while(lifetime.IsBackground&&wait.ElapsedMilliseconds<2000) {Application.DoEvents();Thread.Sleep(10);}
            if(lifetime.IsBackground||!owner.Visible||!owner.ShowInTaskbar)throw new InvalidOperationException("Second launch did not restore the hidden main window through its named signal.");
        }
        using(var reopened=new GuiInstance(scope,false))if(!reopened.IsOwner)throw new InvalidOperationException("GUI mutex leaked after exit.");
    }
}
}
