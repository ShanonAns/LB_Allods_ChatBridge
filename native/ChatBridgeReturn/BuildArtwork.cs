// Build-time artwork conversion using the Windows framework already needed to compile.
using System;
using System.Collections.Generic;
using System.Drawing;
using System.Drawing.Drawing2D;
using System.Drawing.Imaging;
using System.IO;

static class BuildArtwork {
    static Bitmap Resize(Image source,int size) {
        var output=new Bitmap(size,size,PixelFormat.Format32bppArgb);
        using(var graphics=Graphics.FromImage(output)) {
            graphics.Clear(Color.Transparent);graphics.CompositingMode=CompositingMode.SourceCopy;
            graphics.InterpolationMode=InterpolationMode.HighQualityBicubic;graphics.PixelOffsetMode=PixelOffsetMode.HighQuality;
            double scale=Math.Min((double)size/source.Width,(double)size/source.Height);
            int width=Math.Max(1,(int)Math.Round(source.Width*scale)),height=Math.Max(1,(int)Math.Round(source.Height*scale));
            graphics.DrawImage(source,new Rectangle((size-width)/2,(size-height)/2,width,height),0,0,source.Width,source.Height,GraphicsUnit.Pixel);
        }
        return output;
    }
    static byte[] IconImage(Bitmap bitmap) {
        int size=bitmap.Width,stride=((size+31)/32)*4;
        using(var memory=new MemoryStream())using(var writer=new BinaryWriter(memory)) {
            writer.Write(40);writer.Write(size);writer.Write(size*2);writer.Write((short)1);writer.Write((short)32);
            writer.Write(0);writer.Write(size*size*4);writer.Write(0);writer.Write(0);writer.Write(0);writer.Write(0);
            for(int y=size-1;y>=0;y--)for(int x=0;x<size;x++) {Color color=bitmap.GetPixel(x,y);writer.Write(color.B);writer.Write(color.G);writer.Write(color.R);writer.Write(color.A);}
            for(int y=size-1;y>=0;y--) {
                byte[] mask=new byte[stride];for(int x=0;x<size;x++)if(bitmap.GetPixel(x,y).A==0)mask[x/8]|=(byte)(128>>(x%8));writer.Write(mask);
            }
            return memory.ToArray();
        }
    }
    static int Main(string[] args) {
        if(args.Length!=3)throw new ArgumentException("Expected source PNG, output ICO and output banner PNG.");
        int[] sizes={16,20,24,32,40,48,64,96,128,256};var images=new List<byte[]>();
        using(var source=Image.FromFile(args[0])) {
            if(source.Width<16||source.Height<16)throw new InvalidDataException("Artwork is too small.");
            foreach(int size in sizes)using(var resized=Resize(source,size))images.Add(IconImage(resized));
            using(var preview=Resize(source,256))preview.Save(args[2],ImageFormat.Png);
        }
        using(var writer=new BinaryWriter(File.Create(args[1]))) {
            writer.Write((short)0);writer.Write((short)1);writer.Write((short)sizes.Length);
            int offset=6+16*sizes.Length;
            for(int i=0;i<sizes.Length;i++) {
                writer.Write((byte)(sizes[i]==256?0:sizes[i]));writer.Write((byte)(sizes[i]==256?0:sizes[i]));writer.Write((byte)0);writer.Write((byte)0);
                writer.Write((short)1);writer.Write((short)32);writer.Write(images[i].Length);writer.Write(offset);offset+=images[i].Length;
            }
            foreach(byte[] data in images)writer.Write(data);
        }
        return 0;
    }
}
