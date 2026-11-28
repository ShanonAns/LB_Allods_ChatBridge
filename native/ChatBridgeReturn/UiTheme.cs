using System;
using System.Drawing;
using System.Drawing.Drawing2D;
using System.Windows.Forms;

namespace ChatBridgeReturn {
static class Branding {
    public static readonly Bitmap Artwork=LoadArtwork();
    static System.IO.Stream Resource(string name) {
        var stream=typeof(Branding).Assembly.GetManifestResourceStream("ChatBridgeReturn.Branding."+name);
        if(stream==null)throw new System.IO.IOException("程序图标资源缺失，请重新获取程序。");return stream;
    }
    static Bitmap LoadArtwork() {using(var stream=Resource("Artwork"))using(var image=Image.FromStream(stream))return new Bitmap(image);}
    public static Icon CreateIcon(int width=32,int height=32) {using(var stream=Resource("Icon"))using(var icon=new Icon(stream,width,height))return (Icon)icon.Clone();}
    public static void VerifyResources() {
        if(Artwork.Width!=256||Artwork.Height!=256||Artwork.GetPixel(0,0).A!=0)throw new Exception("Application artwork lost its size or transparency.");
        using(var actualIcon=Icon.ExtractAssociatedIcon(typeof(Branding).Assembly.Location)) {
            if(actualIcon==null)throw new Exception("Win32 executable icon missing.");
            using(var expectedIcon=CreateIcon(actualIcon.Width,actualIcon.Height))using(var actual=actualIcon.ToBitmap())using(var expected=expectedIcon.ToBitmap()) {
                int visible=0;
                for(int y=0;y<expected.Height;y++)for(int x=0;x<expected.Width;x++)if(expected.GetPixel(x,y).A==255) {
                    visible++;if(actual.GetPixel(x,y).ToArgb()!=expected.GetPixel(x,y).ToArgb())throw new Exception("Executable icon differs from embedded wizard artwork.");
                }
                if(visible<100)throw new Exception("Application icon is empty.");
            }
        }
    }
}

static class Theme {
    public static readonly Color Navy=Color.FromArgb(24,35,57);
    public static readonly Color Ink=Color.FromArgb(30,42,65),Muted=Color.FromArgb(91,107,129),Accent=Color.FromArgb(75,89,211),Canvas=Color.FromArgb(242,245,250),Line=Color.FromArgb(223,230,239);
    public static void RunPaintTests() {
        PaintCorners(new SoftButton {Primary=true,Text="Paint fixture"},Color.FromArgb(247,249,253));
        PaintCorners(new NavigationButton {Selected=true,Text="Navigation",Detail="Paint fixture"},Navy);
        PaintCorners(new SoftCard(),Canvas);
        Console.WriteLine("PASS: rounded button, navigation and card corners match their parent background at 96/144 bitmap DPI");
    }
    static void PaintCorners(Control control,Color background) {
        using(var parent=new Panel {BackColor=background,Size=new Size(260,120)})using(control) {
            control.AutoSize=false;control.Dock=DockStyle.None;control.Location=Point.Empty;control.Size=new Size(240,100);
            parent.Controls.Add(control);parent.CreateControl();control.CreateControl();
            foreach(float dpi in new[]{96f,144f})using(var bitmap=new Bitmap(control.Width,control.Height)) {
                bitmap.SetResolution(dpi,dpi);
                using(var graphics=Graphics.FromImage(bitmap))graphics.Clear(Color.Magenta);
                control.DrawToBitmap(bitmap,new Rectangle(Point.Empty,control.Size));
                foreach(var corner in new[]{new Point(0,0),new Point(bitmap.Width-1,0),new Point(0,bitmap.Height-1),new Point(bitmap.Width-1,bitmap.Height-1)})
                    if(bitmap.GetPixel(corner.X,corner.Y).ToArgb()!=background.ToArgb())
                        throw new InvalidOperationException(control.GetType().Name+" corner lost parent background at "+dpi+" bitmap DPI: "+corner);
                if(bitmap.GetPixel(bitmap.Width/2,10).ToArgb()==background.ToArgb())
                    throw new InvalidOperationException(control.GetType().Name+" paint fixture did not draw its interior.");
            }
        }
    }
    public static GraphicsPath Round(RectangleF rect,float radius) {
        float d=Math.Min(radius*2,Math.Min(rect.Width,rect.Height));var p=new GraphicsPath();
        p.AddArc(rect.X,rect.Y,d,d,180,90);p.AddArc(rect.Right-d,rect.Y,d,d,270,90);p.AddArc(rect.Right-d,rect.Bottom-d,d,d,0,90);p.AddArc(rect.X,rect.Bottom-d,d,d,90,90);p.CloseFigure();return p;
    }
}
sealed class SoftCard : Panel {
    public SoftCard() {DoubleBuffered=true;BackColor=Color.White;Padding=new Padding(20);Margin=new Padding(0,0,0,16);AutoSize=true;AutoSizeMode=AutoSizeMode.GrowAndShrink;Dock=DockStyle.Top;}
    protected override void OnPaint(PaintEventArgs e) {
        e.Graphics.Clear(Parent!=null?Parent.BackColor:Theme.Canvas);
        base.OnPaint(e);e.Graphics.SmoothingMode=SmoothingMode.AntiAlias;
        var bounds=new RectangleF(1,2,Width-3,Height-4);
        using(var shadow=Theme.Round(new RectangleF(bounds.X,bounds.Y+2,bounds.Width,bounds.Height),14))using(var b=new SolidBrush(Color.FromArgb(14,30,42,65)))e.Graphics.FillPath(b,shadow);
        using(var p=Theme.Round(bounds,14))using(var b=new SolidBrush(BackColor))using(var pen=new Pen(Theme.Line)) {e.Graphics.FillPath(b,p);e.Graphics.DrawPath(pen,p);}
    }
}
sealed class SoftButton : Button {
    public bool Primary;public bool Selected;
    public SoftButton() {FlatStyle=FlatStyle.Flat;FlatAppearance.BorderSize=0;Cursor=Cursors.Hand;AutoSize=true;Padding=new Padding(16,9,16,9);Margin=new Padding(0,0,10,6);BackColor=Color.White;ForeColor=Theme.Ink;SetStyle(ControlStyles.UserPaint|ControlStyles.AllPaintingInWmPaint|ControlStyles.OptimizedDoubleBuffer,true);}
    protected override void OnPaint(PaintEventArgs e) {
        e.Graphics.Clear(Parent!=null?Parent.BackColor:Color.White);
        e.Graphics.SmoothingMode=SmoothingMode.AntiAlias;bool hover=ClientRectangle.Contains(PointToClient(Cursor.Position));
        Color fill=!Enabled?Color.FromArgb(232,236,244):Primary?Theme.Accent:Selected?Color.FromArgb(230,235,255):hover?Color.FromArgb(240,243,251):Color.White;
        using(var p=Theme.Round(new RectangleF(0,0,Width-1,Height-1),10))using(var b=new SolidBrush(fill))using(var pen=new Pen(Primary?fill:Selected?Theme.Accent:Theme.Line)) {e.Graphics.FillPath(b,p);e.Graphics.DrawPath(pen,p);}
        TextRenderer.DrawText(e.Graphics,Text,Font,ClientRectangle,!Enabled?Theme.Muted:Primary?Color.White:Selected?Theme.Accent:ForeColor,TextFormatFlags.HorizontalCenter|TextFormatFlags.VerticalCenter|TextFormatFlags.EndEllipsis);
        if(Focused&&ShowFocusCues)ControlPaint.DrawFocusRectangle(e.Graphics,Rectangle.Inflate(ClientRectangle,-5,-5));
    }
}
sealed class ContentTabs : TabControl {
    public ContentTabs() {Appearance=TabAppearance.FlatButtons;SizeMode=TabSizeMode.Fixed;ItemSize=new Size(0,1);Multiline=true;Padding=Point.Empty;TabStop=false;}
    protected override void WndProc(ref Message m) {if(m.Msg==0x1328&&!DesignMode)m.Result=(IntPtr)1;else base.WndProc(ref m);}
}
sealed class NavigationButton : Button {
    public bool Selected;public string Detail;
    public NavigationButton() {FlatStyle=FlatStyle.Flat;FlatAppearance.BorderSize=0;BackColor=Theme.Navy;ForeColor=Color.White;Margin=new Padding(0,0,0,8);Cursor=Cursors.Hand;SetStyle(ControlStyles.UserPaint|ControlStyles.AllPaintingInWmPaint|ControlStyles.OptimizedDoubleBuffer,true);}
    protected override void OnPaint(PaintEventArgs e) {
        e.Graphics.Clear(Parent!=null?Parent.BackColor:Theme.Navy);
        float scale=e.Graphics.DpiX/96f;e.Graphics.SmoothingMode=SmoothingMode.AntiAlias;bool hover=ClientRectangle.Contains(PointToClient(Cursor.Position));
        using(var p=Theme.Round(new RectangleF(0,0,Width-1,Height-1),10*scale))using(var b=new SolidBrush(Selected?Color.FromArgb(63,79,126):hover?Color.FromArgb(37,52,80):Theme.Navy))e.Graphics.FillPath(b,p);
        if(Selected)using(var pen=new Pen(Color.FromArgb(163,178,255),3*scale))e.Graphics.DrawLine(pen,3*scale,15*scale,3*scale,Height-15*scale);
        var title=new Rectangle((int)(17*scale),(int)(8*scale),Width-(int)(24*scale),(int)(25*scale));
        using(var f=new Font("Microsoft YaHei UI",11,FontStyle.Bold))TextRenderer.DrawText(e.Graphics,Text,f,title,Selected?Color.White:Color.FromArgb(210,220,239),TextFormatFlags.Left|TextFormatFlags.VerticalCenter|TextFormatFlags.NoPrefix);
        using(var f=new Font("Microsoft YaHei UI",8.5f))TextRenderer.DrawText(e.Graphics,Detail,f,new Rectangle(title.X,(int)(34*scale),title.Width,(int)(19*scale)),Color.FromArgb(160,179,212),TextFormatFlags.Left|TextFormatFlags.NoPrefix);
        if(Focused&&ShowFocusCues)ControlPaint.DrawFocusRectangle(e.Graphics,Rectangle.Inflate(ClientRectangle,-5,-5));
    }
}
sealed class BrandBanner : Panel {
    public BrandBanner() {DoubleBuffered=true;Height=94;Dock=DockStyle.Top;Margin=Padding.Empty;}
    protected override void OnPaint(PaintEventArgs e) {
        base.OnPaint(e);float scale=e.Graphics.DpiX/96f;e.Graphics.SmoothingMode=SmoothingMode.AntiAlias;
        using(var b=new LinearGradientBrush(ClientRectangle,Theme.Navy,Color.FromArgb(48,61,105),0f))e.Graphics.FillRectangle(b,ClientRectangle);
        using(var pen=new Pen(Color.FromArgb(45,169,184,244)))for(int i=0;i<4;i++)e.Graphics.DrawArc(pen,new RectangleF(Width-(340-i*35)*scale,-100*scale,(390-i*25)*scale,(330-i*25)*scale),10,170);
        e.Graphics.InterpolationMode=InterpolationMode.HighQualityBicubic;e.Graphics.DrawImage(Branding.Artwork,new Rectangle((int)(24*scale),(int)(6*scale),(int)(82*scale),(int)(82*scale)));
        using(var f=new Font("Microsoft YaHei UI",17,FontStyle.Bold))using(var b=new SolidBrush(Color.White))e.Graphics.DrawString("LB_Allods_ChatBridge",f,b,118*scale,19*scale);
        using(var f=new Font("Microsoft YaHei UI",10))using(var b=new SolidBrush(Color.FromArgb(194,208,238)))e.Graphics.DrawString("巫师之怒聊天助手  ·  游戏内交流，后台翻译",f,b,120*scale,55*scale);
        var badge=new RectangleF(Width-146*scale,31*scale,112*scale,31*scale);
        using(var path=Theme.Round(badge,15*scale))using(var b=new SolidBrush(Color.FromArgb(47,255,255,255)))e.Graphics.FillPath(b,path);
        using(var f=new Font("Microsoft YaHei UI",10,FontStyle.Bold))TextRenderer.DrawText(e.Graphics,"1.0  正式版",f,Rectangle.Round(badge),Color.FromArgb(225,231,255),TextFormatFlags.HorizontalCenter|TextFormatFlags.VerticalCenter);
    }
}
sealed class ReadingPreview : Control {
    public ReadingPreview() {DoubleBuffered=true;Height=155;Dock=DockStyle.Top;BackColor=Theme.Navy;Margin=new Padding(0,12,0,8);}
    void ChatRun(Graphics graphics,string text,Color color,ref int x,ref int y) {
        var elements=System.Globalization.StringInfo.GetTextElementEnumerator(text);
        while(elements.MoveNext()) {
            string element=elements.GetTextElement();var flags=TextFormatFlags.NoPadding|TextFormatFlags.NoPrefix;
            Size measured=TextRenderer.MeasureText(graphics,element,Font,Size.Empty,flags);
            if(x+measured.Width>Width-16) {x=16;y+=Font.Height+3;}
            TextRenderer.DrawText(graphics,element,Font,new Point(x,y),color,flags);x+=measured.Width;
        }
    }
    protected override void OnPaint(PaintEventArgs e) {
        base.OnPaint(e);e.Graphics.SmoothingMode=SmoothingMode.AntiAlias;using(var p=Theme.Round(new RectangleF(0,0,Width-1,Height-1),10))using(var b=new SolidBrush(BackColor))e.Graphics.FillPath(b,p);
        using(var f=new Font(Font.FontFamily,10))TextRenderer.DrawText(e.Graphics,"阅读效果预览 · 示例 · 上旧下新",f,new Rectangle(16,12,Width-32,25),Color.FromArgb(173,188,211),TextFormatFlags.Left);
        int x=16,y=48;ChatRun(e.Graphics,"[队伍] 玩家A：集合完成。",Color.FromArgb(108,172,255),ref x,ref y);ChatRun(e.Graphics,"（Ready.）",Color.FromArgb(174,184,202),ref x,ref y);
        x=16;y+=Font.Height+10;ChatRun(e.Graphics,"[团队] 玩家B：出发。",Color.FromArgb(255,178,99),ref x,ref y);ChatRun(e.Graphics,"（Let's go.）",Color.FromArgb(174,184,202),ref x,ref y);
    }
}
/// <summary>A dependency-free, responsive three-step guide for the first run.</summary>
sealed class QuickStartIllustration : Control {
    readonly string[] titles,details;
    bool changingHeight;
    public QuickStartIllustration(bool api=false) {
        titles=api?new[]{"打开平台","创建密钥","粘贴到助手"}:new[]{"找到游戏","选择翻译","游戏内启用"};
        details=api?new[]{"点击下方链接并登录","在 API Keys 页复制新密钥","首页选 DeepSeek 后粘贴"}:new[]{"自动查找或选安装目录","免费服务可直接开始","启用插件和用户插件日志"};
        DoubleBuffered=true;Dock=DockStyle.Top;Height=112;Margin=new Padding(0,8,0,10);BackColor=Theme.Canvas;
        TabStop=false;AccessibleRole=AccessibleRole.Graphic;AccessibleName=api?"DeepSeek 设置：打开平台、创建密钥、粘贴到助手":"快速开始：找到游戏、选择翻译、游戏内启用";
    }
    protected override void OnSizeChanged(EventArgs e) {
        base.OnSizeChanged(e);if(changingHeight)return;
        int desired=Width>0&&Width<480?190:112;
        if(Height!=desired) {changingHeight=true;Height=desired;changingHeight=false;}
        Invalidate();
    }
    protected override void OnPaint(PaintEventArgs e) {
        base.OnPaint(e);if(Width<40||Height<40)return;
        e.Graphics.SmoothingMode=SmoothingMode.AntiAlias;
        bool stacked=Width<480;
        if(stacked) {
            int pad=5,rowHeight=50,gap=8;
            for(int i=0;i<3;i++) {
                int y=pad+i*(rowHeight+gap);var card=new Rectangle(5,y,Width-10,rowHeight);
                DrawCard(e.Graphics,card,i,true);
                if(i<2)DrawDownArrow(e.Graphics,Width/2,y+rowHeight+1);
            }
        } else {
            int pad=4,gap=24,cardWidth=(Width-pad*2-gap*2)/3;
            for(int i=0;i<3;i++) {
                int x=pad+i*(cardWidth+gap);var card=new Rectangle(x,5,cardWidth,Height-10);
                DrawCard(e.Graphics,card,i,false);
                if(i<2)DrawRightArrow(e.Graphics,x+cardWidth+gap/2,Height/2);
            }
        }
    }
    void DrawCard(Graphics graphics,Rectangle bounds,int index,bool stacked) {
        using(var path=Theme.Round(new RectangleF(bounds.X,bounds.Y,bounds.Width-1,bounds.Height-1),10))
        using(var fill=new SolidBrush(Color.White))using(var border=new Pen(Theme.Line)) {
            graphics.FillPath(fill,path);graphics.DrawPath(border,path);
        }
        int badgeX=bounds.X+24,badgeY=stacked?bounds.Y+bounds.Height/2:bounds.Y+27;
        using(var fill=new SolidBrush(Color.FromArgb(230,235,255)))using(var pen=new Pen(Color.FromArgb(194,204,246))) {
            graphics.FillEllipse(fill,badgeX-14,badgeY-14,28,28);graphics.DrawEllipse(pen,badgeX-14,badgeY-14,28,28);
        }
        using(var font=new Font("Microsoft YaHei UI",10,FontStyle.Bold))
            TextRenderer.DrawText(graphics,(index+1).ToString(),font,new Rectangle(badgeX-12,badgeY-11,24,22),Theme.Accent,TextFormatFlags.HorizontalCenter|TextFormatFlags.VerticalCenter|TextFormatFlags.NoPadding);
        int textX=stacked?bounds.X+48:bounds.X+12;
        int titleY=stacked?bounds.Y+5:bounds.Y+49;
        int textWidth=stacked?bounds.Width-58:bounds.Width-24;
        using(var titleFont=new Font("Microsoft YaHei UI",9.5f,FontStyle.Bold))
            TextRenderer.DrawText(graphics,titles[index],titleFont,new Rectangle(textX,titleY,textWidth,20),Theme.Ink,TextFormatFlags.Left|TextFormatFlags.VerticalCenter|TextFormatFlags.EndEllipsis|TextFormatFlags.NoPrefix);
        var detailBounds=stacked?new Rectangle(textX,bounds.Y+25,textWidth,20):new Rectangle(bounds.X+10,bounds.Y+70,bounds.Width-20,32);
        using(var detailFont=new Font("Microsoft YaHei UI",8.5f))
            TextRenderer.DrawText(graphics,details[index],detailFont,detailBounds,Theme.Muted,TextFormatFlags.Left|TextFormatFlags.VerticalCenter|TextFormatFlags.WordBreak|TextFormatFlags.EndEllipsis|TextFormatFlags.NoPrefix);
    }
    void DrawRightArrow(Graphics graphics,int centerX,int centerY) {
        using(var pen=new Pen(Color.FromArgb(155,Theme.Accent),2)) {
            graphics.DrawLine(pen,centerX-5,centerY,centerX+5,centerY);
            graphics.DrawLine(pen,centerX+1,centerY-4,centerX+5,centerY);
            graphics.DrawLine(pen,centerX+1,centerY+4,centerX+5,centerY);
        }
    }
    void DrawDownArrow(Graphics graphics,int centerX,int centerY) {
        using(var pen=new Pen(Color.FromArgb(155,Theme.Accent),2)) {
            graphics.DrawLine(pen,centerX,centerY-3,centerX,centerY+3);
            graphics.DrawLine(pen,centerX-4,centerY-1,centerX,centerY+3);
            graphics.DrawLine(pen,centerX+4,centerY-1,centerX,centerY+3);
        }
    }
}
}
