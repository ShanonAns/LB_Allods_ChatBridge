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
    public static readonly Color Navy=Color.FromArgb(31,26,52), Ink=Color.FromArgb(37,32,58), Muted=Color.FromArgb(99,96,120);
    public static readonly Color Accent=Color.FromArgb(103,67,211), AccentSoft=Color.FromArgb(241,237,255), Canvas=Color.FromArgb(247,247,251);
    public static readonly Color Line=Color.FromArgb(226,224,236), Warning=Color.FromArgb(142,84,17), Success=Color.FromArgb(22,116,87);
    public static void RunPaintTests() {
        PaintCorners(new SoftButton {Primary=true,Text="Paint fixture"},Color.FromArgb(247,249,253));
        PaintCorners(new NavigationButton {Selected=true,Text="Navigation",Symbol=Glyph.Overview},Navy);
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
// All icons are drawn in a 24-unit square, independent of installed symbol fonts.
enum Glyph { None, Overview, Sliders, Book, Info, Tray, Play, Pause, Down, Up, Right, Service, Folder, Done, Queue, Reuse, Dropped, Chat, Search, Shield }
static class Ink {
    public static void Icon(Graphics g,Glyph glyph,Color color,float x,float y,float size) {
        if(glyph==Glyph.None||size<=0)return;
        var state=g.Save();
        try {
            g.SmoothingMode=SmoothingMode.AntiAlias;g.TranslateTransform(x,y);g.ScaleTransform(size/24f,size/24f);
            using(var pen=new Pen(color,1.85f) {StartCap=LineCap.Round,EndCap=LineCap.Round,LineJoin=LineJoin.Round})
            using(var fill=new SolidBrush(color)) {
                switch(glyph) {
                    case Glyph.Overview:
                        for(int row=0;row<2;row++)for(int col=0;col<2;col++)using(var box=Theme.Round(new RectangleF(2.5f+11*col,2.5f+11*row,7.5f,7.5f),1.8f))g.DrawPath(pen,box);break;
                    case Glyph.Sliders:
                        g.DrawLine(pen,2,7,6,7);g.DrawEllipse(pen,6,4,6,6);g.DrawLine(pen,12,7,22,7);
                        g.DrawLine(pen,2,17,12,17);g.DrawEllipse(pen,12,14,6,6);g.DrawLine(pen,18,17,22,17);break;
                    case Glyph.Book:
                        for(int i=0;i<2;i++) {float end=i==0?2:22,mid=i==0?8:16;
                            g.DrawBezier(pen,12,6,mid,3,end,4,end,4);g.DrawLine(pen,end,4,end,18);
                            g.DrawBezier(pen,end,18,end,18,mid,17,12,20);}g.DrawLine(pen,12,6,12,20);break;
                    case Glyph.Info:
                        g.DrawEllipse(pen,2.5f,2.5f,19,19);g.FillEllipse(fill,10.75f,6.4f,2.5f,2.5f);g.DrawLine(pen,12,11.5f,12,17);break;
                    case Glyph.Tray:
                        g.DrawLine(pen,12,3,12,14);g.DrawLines(pen,new[]{new Point(7,9),new Point(12,14),new Point(17,9)});
                        g.DrawLines(pen,new[]{new Point(3,14),new Point(3,20),new Point(21,20),new Point(21,14)});break;
                    case Glyph.Play:g.FillPolygon(fill,new[]{new Point(6,3),new Point(21,12),new Point(6,21)});break;
                    case Glyph.Pause:g.FillRectangle(fill,5,4,5,16);g.FillRectangle(fill,14,4,5,16);break;
                    case Glyph.Down:case Glyph.Up:
                        int d=glyph==Glyph.Down?1:-1;g.DrawLines(pen,new[]{new Point(5,12-3*d),new Point(12,12+3*d),new Point(19,12-3*d)});break;
                    case Glyph.Right:g.DrawLines(pen,new[]{new Point(9,5),new Point(16,12),new Point(9,19)});break;
                    case Glyph.Folder:
                        g.DrawPolygon(pen,new[]{new Point(2,5),new Point(9,5),new Point(12,8),new Point(22,8),new Point(22,20),new Point(2,20)});g.DrawLine(pen,2,11,22,11);break;
                    case Glyph.Service:
                        g.DrawEllipse(pen,2.5f,2.5f,19,19);g.DrawEllipse(pen,7.5f,2.5f,9,19);g.DrawLine(pen,3,12,21,12);break;
                    case Glyph.Done:
                        g.DrawEllipse(pen,2.5f,2.5f,19,19);g.DrawLines(pen,new[]{new Point(7,12),new Point(11,16),new Point(17,9)});break;
                    case Glyph.Queue:
                        g.DrawEllipse(pen,2.5f,2.5f,19,19);g.DrawLines(pen,new[]{new Point(12,6),new Point(12,12),new Point(16,14)});break;
                    case Glyph.Reuse:
                        g.DrawArc(pen,3,3,18,18,195,138);g.DrawLines(pen,new[]{new Point(20,3),new Point(20,8),new Point(15,8)});
                        g.DrawArc(pen,3,3,18,18,15,138);g.DrawLines(pen,new[]{new Point(4,21),new Point(4,16),new Point(9,16)});break;
                    case Glyph.Dropped:
                        g.DrawEllipse(pen,2.5f,2.5f,19,19);g.DrawLine(pen,8,12,16,12);break;
                    case Glyph.Chat:
                        g.DrawPolygon(pen,new[]{new Point(2,4),new Point(22,4),new Point(22,17),new Point(11,17),new Point(6,21),new Point(6,17),new Point(2,17)});g.DrawLine(pen,7,10,17,10);break;
                    case Glyph.Search:g.DrawEllipse(pen,3,3,13,13);g.DrawLine(pen,14,14,21,21);break;
                    case Glyph.Shield:g.DrawLines(pen,new[]{new Point(12,2),new Point(21,6),new Point(19,16),new Point(12,22),new Point(5,16),new Point(3,6),new Point(12,2)});break;
                }
            }
        }finally {g.Restore(state);}
    }
    public static void Star(Graphics g,Color color,float x,float y,float r) {
        using(var b=new SolidBrush(color))g.FillPolygon(b,new[]{new PointF(x,y-r),new PointF(x+.24f*r,y-.24f*r),new PointF(x+.8f*r,y),new PointF(x+.24f*r,y+.24f*r),new PointF(x,y+r),new PointF(x-.24f*r,y+.24f*r),new PointF(x-.8f*r,y),new PointF(x-.24f*r,y-.24f*r)});
    }
    public static void Portrait(Graphics g,Rectangle bounds) {
        if(bounds.Width<4||bounds.Height<4)return;
        var gradient=new ColorBlend(4) {Positions=new[]{0f,.24f,.7f,1f},Colors=new[]{Theme.AccentSoft,Color.FromArgb(227,218,255),Color.FromArgb(165,140,234),Color.FromArgb(113,84,188)}};
        using(var wash=new LinearGradientBrush(new PointF(bounds.Left-2,0),new PointF(bounds.Right+2,0),Theme.AccentSoft,Theme.Navy)) {wash.InterpolationColors=gradient;g.FillRectangle(wash,bounds);}
        float span=Math.Min(bounds.Width*.80f,bounds.Height*1.01f),cx=bounds.Left+bounds.Width*.58f,cy=bounds.Height*.50f;
        using(var pen=new Pen(Color.FromArgb(105,Color.White),1f)) {
            for(int i=0;i<3;i++) {float r=span*(.48f+i*.093f);g.DrawEllipse(pen,cx-r,cy-r,2*r,2*r);}
            var state=g.Save();g.TranslateTransform(cx,cy);g.RotateTransform(-29);g.DrawEllipse(pen,-span*.85f,-span*.26f,span*1.7f,span*.52f);g.Restore(state);
        }
        for(int i=0;i<32;i++) {
            float x=bounds.X+bounds.Width*(.14f+(i*41%83)/100f),y=(i*37%97+1)*bounds.Height/100f;
            Star(g,Color.FromArgb(200,Color.White),x,y,span*(i%7==0?.035f:.009f));
        }
        g.InterpolationMode=InterpolationMode.HighQualityBicubic;
        g.DrawImage(Branding.Artwork,new RectangleF(cx-span*.5f,cy-span*.5f,span,span));
    }
}
sealed class SoftCard : Panel {
    public bool Portrait;
    public SoftCard() {DoubleBuffered=true;ResizeRedraw=true;BackColor=Color.White;Padding=new Padding(22,19,22,19);Margin=new Padding(0,0,0,14);AutoSize=true;AutoSizeMode=AutoSizeMode.GrowAndShrink;Dock=DockStyle.Top;}
    protected override void OnPaint(PaintEventArgs e) {
        Graphics g=e.Graphics;g.Clear(Parent!=null?Parent.BackColor:Theme.Canvas);
        if(Width<5||Height<5)return;
        g.SmoothingMode=SmoothingMode.AntiAlias;
        using(var path=Theme.Round(new RectangleF(1,1,Width-3,Height-3),15*g.DpiX/96f))
        using(var fill=new SolidBrush(BackColor))using(var edge=new Pen(Portrait?Color.FromArgb(220,210,251):Theme.Line)) {
            g.FillPath(fill,path);
            if(Portrait&&Padding.Right>40) {
                var state=g.Save();g.SetClip(path,CombineMode.Intersect);
                Ink.Portrait(g,new Rectangle(Width-Padding.Right,0,Padding.Right,Height));g.Restore(state);
            }
            g.DrawPath(edge,path);
        }
        base.OnPaint(e);
    }
}
sealed class SoftButton : Button {
    public bool Primary,Disclosure,Quiet;
    public Glyph Symbol;
    bool pressed;
    public SoftButton() {
        FlatStyle=FlatStyle.Flat;FlatAppearance.BorderSize=0;Cursor=Cursors.Hand;AutoSize=true;
        Padding=new Padding(14,7,14,7);Margin=new Padding(0,0,10,6);BackColor=Color.White;ForeColor=Theme.Ink;
        SetStyle(ControlStyles.UserPaint|ControlStyles.AllPaintingInWmPaint|ControlStyles.OptimizedDoubleBuffer|ControlStyles.ResizeRedraw,true);
    }
    protected override void OnMouseDown(MouseEventArgs e) {pressed=e.Button==MouseButtons.Left;base.OnMouseDown(e);Invalidate();}
    protected override void OnMouseUp(MouseEventArgs e) {pressed=false;base.OnMouseUp(e);Invalidate();}
    protected override void OnMouseCaptureChanged(EventArgs e) {pressed=false;base.OnMouseCaptureChanged(e);Invalidate();}
    protected override void OnPaint(PaintEventArgs e) {
        Graphics g=e.Graphics;Color parent=Parent!=null?Parent.BackColor:Color.White;g.Clear(parent);
        if(Width<3||Height<3)return;
        g.SmoothingMode=SmoothingMode.AntiAlias;float scale=g.DpiX/96f;
        bool hover=Enabled&&ClientRectangle.Contains(PointToClient(Cursor.Position));
        Color fill=Primary?(pressed?Color.FromArgb(72,39,163):hover?Color.FromArgb(87,51,190):Theme.Accent):
            pressed?Color.FromArgb(228,220,254):hover?Theme.AccentSoft:Quiet?parent:Color.White;
        if(!Enabled)fill=Color.FromArgb(241,240,246);
        Color text=!Enabled?Color.FromArgb(132,128,150):Primary?Color.White:Quiet||hover?Theme.Accent:ForeColor;
        using(var p=Theme.Round(new RectangleF(.5f,.5f,Width-2,Height-2),(Disclosure?12:9)*scale))
        using(var b=new SolidBrush(fill))using(var pen=new Pen(Primary||Quiet?fill:hover?Color.FromArgb(191,173,244):Theme.Line)) {g.FillPath(b,p);g.DrawPath(pen,p);}
        var bounds=ClientRectangle;string caption=Text;
        var flags=TextFormatFlags.VerticalCenter|TextFormatFlags.SingleLine|TextFormatFlags.EndEllipsis|TextFormatFlags.NoPrefix|TextFormatFlags.NoPadding;
        if(Disclosure) {
            bool open=Text.StartsWith("收起",StringComparison.Ordinal);caption=AccessibleName??Text;
            int left=(int)(21*scale);bounds=new Rectangle(left,0,Math.Max(1,Width-left*3),Height);
            Ink.Icon(g,open?Glyph.Up:Glyph.Down,open?Theme.Accent:Theme.Muted,Width-40*scale,Height/2f-9*scale,18*scale);
            if(open)text=Theme.Accent;
        } else {
            flags|=TextFormatFlags.HorizontalCenter;
            if(Symbol!=Glyph.None) {
                int reserve=(int)(25*scale),tw=TextRenderer.MeasureText(g,caption,Font,Size.Empty,TextFormatFlags.NoPadding|TextFormatFlags.NoPrefix|TextFormatFlags.SingleLine).Width;
                float left=Math.Max(4*scale,(Width-reserve-tw)/2f);
                Ink.Icon(g,Symbol,text,left,(Height-18*scale)/2f,18*scale);
                bounds.X=(int)Math.Round(left)+reserve;bounds.Width=Math.Max(1,Width-bounds.X-3);
                flags&=~TextFormatFlags.HorizontalCenter;
            }
        }
        TextRenderer.DrawText(g,caption,Font,bounds,text,flags);
        if(Focused&&ShowFocusCues)ControlPaint.DrawFocusRectangle(g,Rectangle.Inflate(ClientRectangle,-5,-5),text,fill);
    }
}
sealed class ContentTabs : TabControl {
    public ContentTabs() {Appearance=TabAppearance.FlatButtons;SizeMode=TabSizeMode.Fixed;ItemSize=new Size(0,1);Multiline=true;Padding=Point.Empty;TabStop=false;}
    protected override void WndProc(ref Message m) {if(m.Msg==0x1328&&!DesignMode)m.Result=(IntPtr)1;else base.WndProc(ref m);}
}
sealed class NavigationButton : Button {
    public bool Selected;
    public Glyph Symbol;
    public NavigationButton() {
        FlatStyle=FlatStyle.Flat;FlatAppearance.BorderSize=0;BackColor=Theme.Navy;ForeColor=Color.White;
        Margin=new Padding(0,0,0,6);Cursor=Cursors.Hand;
        SetStyle(ControlStyles.UserPaint|ControlStyles.AllPaintingInWmPaint|ControlStyles.OptimizedDoubleBuffer|ControlStyles.ResizeRedraw,true);
    }
    protected override void OnPaint(PaintEventArgs e) {
        Graphics g=e.Graphics;g.Clear(Parent!=null?Parent.BackColor:Theme.Navy);
        if(Width<3||Height<3)return;
        float scale=g.DpiX/96f;g.SmoothingMode=SmoothingMode.AntiAlias;
        bool hover=ClientRectangle.Contains(PointToClient(Cursor.Position));
        Color fill=Selected?Color.FromArgb(80,60,140):hover?Color.FromArgb(51,43,80):Theme.Navy;
        using(var p=Theme.Round(new RectangleF(0,0,Width-1,Height-1),10*scale))using(var b=new SolidBrush(fill))g.FillPath(b,p);
        Ink.Icon(g,Symbol,Selected?Color.FromArgb(223,211,255):Color.FromArgb(172,161,209),17*scale,Height/2f-10*scale,20*scale);
        int left=(int)(50*scale);
        TextRenderer.DrawText(g,Text,Font,new Rectangle(left,0,Math.Max(1,Width-left),Height),Selected?Color.White:Color.FromArgb(216,211,233),TextFormatFlags.Left|TextFormatFlags.VerticalCenter|TextFormatFlags.SingleLine|TextFormatFlags.NoPrefix|TextFormatFlags.NoPadding|TextFormatFlags.EndEllipsis);
        if(Focused&&ShowFocusCues)ControlPaint.DrawFocusRectangle(g,Rectangle.Inflate(ClientRectangle,-5,-5),Color.White,fill);
    }
}
sealed class BrandBanner : Control {
    public BrandBanner() {DoubleBuffered=true;ResizeRedraw=true;Dock=DockStyle.Fill;Margin=Padding.Empty;AccessibleName="巫师之怒聊天翻译助手";}
    protected override void OnPaint(PaintEventArgs e) {
        var g=e.Graphics;float s=g.DpiX/96f;g.SmoothingMode=SmoothingMode.AntiAlias;
        float center=Height*.52f;int left=(int)(54*s);
        using(var glow=new LinearGradientBrush(new PointF(6*s,center-20*s),new PointF(40*s,center+20*s),Color.FromArgb(189,157,255),Color.FromArgb(105,68,209)))
        using(var p=Theme.Round(new RectangleF(6*s,center-19*s,38*s,38*s),12*s))g.FillPath(glow,p);
        Ink.Icon(g,Glyph.Chat,Color.White,13*s,center-11*s,22*s);
        Ink.Star(g,Color.FromArgb(247,221,146),41*s,center-15*s,8*s);
        var flags=TextFormatFlags.Left|TextFormatFlags.NoPadding|TextFormatFlags.SingleLine|TextFormatFlags.VerticalCenter;
        using(var font=new Font("Microsoft YaHei UI",12f,FontStyle.Bold))TextRenderer.DrawText(g,"巫师之怒",font,new Rectangle(left,(int)(center-24*s),Width-left,(int)(26*s)),Color.White,flags);
        using(var font=new Font("Microsoft YaHei UI",9f))TextRenderer.DrawText(g,"聊天翻译助手",font,new Rectangle(left,(int)(center+2*s),Width-left,(int)(20*s)),Color.FromArgb(193,183,225),flags);
    }
}
sealed class StarMap : Control {
    public StarMap() {DoubleBuffered=true;ResizeRedraw=true;Dock=DockStyle.Fill;Margin=Padding.Empty;AccessibleName="ChatBridge v"+Distribution.Version;}
    protected override void OnPaint(PaintEventArgs e) {
        var g=e.Graphics;float s=g.DpiX/96f;g.SmoothingMode=SmoothingMode.AntiAlias;
        if(Height>95*s&&Width>10) {
            var state=g.Save();float scale=Math.Min(Width/184f,Math.Min(1.12f*s,Height/260f));
            g.TranslateTransform(Width/2f,Height-49*s);g.ScaleTransform(scale,scale);
            using(var pen=new Pen(Color.FromArgb(69,55,105),1f)) {
                g.DrawEllipse(pen,-152,-71,304,304);g.DrawEllipse(pen,-143,-62,286,286);
                var stars=new[]{new Point(-89,-134),new Point(-42,-106),new Point(1,-170),new Point(32,-122),new Point(83,-149)};
                g.DrawLines(pen,stars);g.DrawLine(pen,stars[1],stars[3]);g.DrawLine(pen,stars[1],new Point(-22,-70));g.DrawLine(pen,stars[3],new Point(-22,-70));
                for(int i=0;i<stars.Length;i++)Ink.Star(g,Color.FromArgb(145,121,208),stars[i].X,stars[i].Y,i==2?8:4);
                Ink.Star(g,Color.FromArgb(235,202,145),-22,-70,6);
                for(int i=0;i<25;i++)Ink.Star(g,Color.FromArgb(117,98,166),i*47%179-89,-(i*67%158+40),i%7==0?2.8f:1.3f);
            }
            g.Restore(state);
        }
        using(var f=new Font("Segoe UI",9.5f))TextRenderer.DrawText(g,"ChatBridge   v"+Distribution.Version,f,new Rectangle(0,Math.Max(0,Height-(int)(54*s)),Width,(int)(28*s)),Color.FromArgb(179,168,211),TextFormatFlags.HorizontalCenter|TextFormatFlags.VerticalCenter|TextFormatFlags.NoPadding);
    }
}
sealed class TranslationStats : Control {
    static readonly string[] Names={"已翻译","排队中","缓存命中","未排入"};
    static readonly Glyph[] Symbols={Glyph.Done,Glyph.Queue,Glyph.Reuse,Glyph.Dropped};
    readonly long[] counts={-1,-1,-1,-1};
    public TranslationStats() {DoubleBuffered=true;ResizeRedraw=true;Dock=DockStyle.Top;Margin=Padding.Empty;Height=86;AccessibleRole=AccessibleRole.StaticText;}
    public void UpdateCounts(long translated,long queued,long cacheHits,long dropped) {
        if(counts[0]==translated&&counts[1]==queued&&counts[2]==cacheHits&&counts[3]==dropped)return;
        counts[0]=translated;counts[1]=queued;counts[2]=cacheHits;counts[3]=dropped;
        AccessibleName=String.Format("已翻译 {0}，排队中 {1}，缓存命中 {2}，未排入 {3}",translated,queued,cacheHits,dropped);Invalidate();
    }
    protected override void OnPaint(PaintEventArgs e) {
        Graphics g=e.Graphics;float scale=g.DpiX/96f;
        using(var pen=new Pen(Theme.Line))using(var label=new Font("Microsoft YaHei UI",9.75f))using(var number=new Font("Segoe UI",19,FontStyle.Bold)) {
            for(int i=0;i<4;i++) {
                int left=i*Width/4,width=Width/4,mid=Height/2;
                if(i!=0)g.DrawLine(pen,left,mid-24*scale,left,mid+24*scale);
                bool warning=i==3&&counts[i]>0;
                var flags=TextFormatFlags.NoPadding|TextFormatFlags.NoPrefix|TextFormatFlags.SingleLine|TextFormatFlags.VerticalCenter;
                int tw=TextRenderer.MeasureText(g,Names[i],label,Size.Empty,flags).Width;
                int x=left+(width-tw-(int)(23*scale))/2;
                Ink.Icon(g,Symbols[i],warning?Theme.Warning:i==0?Theme.Success:i==1?Color.FromArgb(56,106,190):i==2?Theme.Accent:Theme.Muted,x,mid-25*scale,16*scale);
                TextRenderer.DrawText(g,Names[i],label,new Rectangle(x+(int)(23*scale),mid-(int)(29*scale),tw+2,(int)(24*scale)),warning?Theme.Warning:Theme.Muted,flags);
                string value=counts[i].ToString("N0");
                var box=new Rectangle(left+3,mid-(int)(6*scale),Math.Max(1,width-6),(int)(38*scale));
                Font font=TextRenderer.MeasureText(g,value,number,Size.Empty,flags).Width<=box.Width?number:label;
                TextRenderer.DrawText(g,value,font,box,warning?Theme.Warning:Theme.Ink,flags|TextFormatFlags.HorizontalCenter|TextFormatFlags.EndEllipsis);
            }
        }
    }
}
sealed class RowIcon : Control {
    public Glyph Symbol;
    public RowIcon() {DoubleBuffered=true;ResizeRedraw=true;Size=new Size(36,36);Anchor=AnchorStyles.Left;Margin=Padding.Empty;AccessibleRole=AccessibleRole.Graphic;}
    protected override void OnPaint(PaintEventArgs e) {
        var g=e.Graphics;g.SmoothingMode=SmoothingMode.AntiAlias;
        using(var brush=new SolidBrush(Theme.AccentSoft))using(var p=Theme.Round(new RectangleF(0,0,Width-1,Height-1),9*g.DpiX/96f))g.FillPath(brush,p);
        Ink.Icon(g,Symbol,Theme.Accent,Width*.22f,Height*.22f,Width*.56f);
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
        details=api?new[]{"点击下方链接并登录","在 API Keys 页复制新密钥","服务设置里选 DeepSeek"}:new[]{"自动查找或选安装目录","免费服务可直接开始","启用插件和用户插件日志"};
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
        using(var fill=new SolidBrush(Theme.AccentSoft))using(var pen=new Pen(Color.FromArgb(215,203,250))) {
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
