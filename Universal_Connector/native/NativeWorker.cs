using System;
using System.IO;
using System.Net;
using System.Net.Sockets;
using System.Text;
using System.Diagnostics;
using System.Security.Cryptography;
using System.Runtime.InteropServices;
using System.Threading;
using System.Collections.Concurrent;

internal static class NativeWorker {
    const string Folder=@"C:\Program Files (x86)\NetViewer 2.0";
    const string Dll=Folder+@"\RSNet.dll";
    const string Hash="96487BE4D86236B63F9AD93913759EA6B9C47D4E170E9E7144FD1AAD764E4B94";
    [DllImport("kernel32.dll",CharSet=CharSet.Unicode,SetLastError=true)] static extern bool SetDllDirectory(string path);
    [DllImport(Dll,CallingConvention=CallingConvention.StdCall)] static extern int RSNetInit();
    [DllImport(Dll,CallingConvention=CallingConvention.StdCall)] static extern int RSNetRelease();
    [DllImport(Dll,CallingConvention=CallingConvention.StdCall)] static extern IntPtr RSNetConnectionStartEx(IntPtr param);
    [DllImport(Dll,CallingConvention=CallingConvention.StdCall)] static extern void RSNetConnectionStop(ref IntPtr connection);
    [DllImport(Dll,CallingConvention=CallingConvention.StdCall)] static extern int RSNetGetDevInfo(IntPtr connection,IntPtr info,int size);
    [DllImport(Dll,CallingConvention=CallingConvention.StdCall)] static extern IntPtr RSNetStartPreview(IntPtr connection,IntPtr param);
    [DllImport(Dll,CallingConvention=CallingConvention.StdCall)] static extern void RSNetStopPreview(IntPtr connection,ref IntPtr preview);
    [UnmanagedFunctionPointer(CallingConvention.StdCall)] delegate void Status(int code,IntPtr user);
    [UnmanagedFunctionPointer(CallingConvention.StdCall)] delegate void Message(int code,IntPtr data,int size,IntPtr user);
    [UnmanagedFunctionPointer(CallingConvention.StdCall)] delegate void Frame(IntPtr data,int size,IntPtr user);
    static readonly Status status=OnStatus;
    static readonly Message message=OnMessage;
    static readonly Frame frame=OnFrame;
    static readonly BlockingCollection<byte[]> queue=new BlockingCollection<byte[]>(64);
    static int stop, overflow;
    static void OnStatus(int code,IntPtr user){}
    static void OnMessage(int code,IntPtr data,int size,IntPtr user){}
    static void OnFrame(IntPtr data,int size,IntPtr user){
        if(Interlocked.CompareExchange(ref stop,0,0)!=0 || data==IntPtr.Zero || size<40 || size>16000000)return;
        try{
            // RSPlay version studied in V3 reads a 40-byte native frame header.
            // Bound every copy by the RSNet callback's reported allocation length.
            int n=Marshal.ReadInt32(data,12);
            if(n<=0 || n>size-40 || n>8*1024*1024)return;
            // Forward only bounded packet payload; the Python AVC parser validates content.
            byte[] packet=new byte[n];
            Marshal.Copy(IntPtr.Add(data,40),packet,0,n);
            if(!queue.TryAdd(packet)){Interlocked.Exchange(ref overflow,1);Interlocked.Exchange(ref stop,1);}
        }catch{Interlocked.Exchange(ref stop,1);}
    }
    static IntPtr Zero(int size){IntPtr p=Marshal.AllocHGlobal(size);for(int i=0;i<size;i+=4)Marshal.WriteInt32(p,i,0);return p;}
    static string Read64(){string s=Console.ReadLine();if(s==null)throw new EndOfStreamException();return Encoding.UTF8.GetString(Convert.FromBase64String(s));}
    static bool PrivateIp(string s){IPAddress ip;if(!IPAddress.TryParse(s,out ip)||ip.AddressFamily!=AddressFamily.InterNetwork)return false;byte[] b=ip.GetAddressBytes();return b[0]==10||b[0]==192&&b[1]==168||b[0]==172&&b[1]>=16&&b[1]<=31;}
    static int Main(){
        try{
            if(IntPtr.Size!=4)return 10;
            using(var f=File.OpenRead(Dll))using(var h=SHA256.Create())if(BitConverter.ToString(h.ComputeHash(f)).Replace("-","")!=Hash)return 11;
            // All sensitive inputs arrive through anonymous stdin; never arguments or disk.
            string ip=Read64(), user=Read64(), pass=Read64();
            int channel=int.Parse(Console.ReadLine()), stream=int.Parse(Console.ReadLine()), port=int.Parse(Console.ReadLine());
            string secret=Console.ReadLine();
            if(!PrivateIp(ip)||channel<1||channel>32||stream<0||stream>1||port<1||port>65535||secret==null||secret.Length!=64||Encoding.Default.GetByteCount(user)>35||Encoding.Default.GetByteCount(pass)>35)return 12;
            using(var tcp=new TcpClient()){
                tcp.Connect(IPAddress.Loopback,port);tcp.SendTimeout=3000;tcp.NoDelay=true;
                using(var writer=new BinaryWriter(tcp.GetStream())){
                    writer.Write(Encoding.ASCII.GetBytes(secret));writer.Flush();
                    Thread watcher=new Thread(delegate(){try{Console.ReadLine();}catch{}Interlocked.Exchange(ref stop,1);});watcher.IsBackground=true;watcher.Start();
                    return Run(ip,user,pass,channel,stream,writer);
                }
            }
        } catch{return 13;}
    }
    static int Run(string ip,string user,string pass,int ch,int stream,BinaryWriter writer){
        IntPtr conn=IntPtr.Zero, preview=IntPtr.Zero,p=IntPtr.Zero,q=IntPtr.Zero,info=IntPtr.Zero,ipPtr=IntPtr.Zero,userPtr=IntPtr.Zero,passPtr=IntPtr.Zero;
        bool init=false;
        try{
            Directory.SetCurrentDirectory(Folder);
            if(!SetDllDirectory(Folder))return 14;
            if(RSNetInit()==0)return 2;init=true;
            ipPtr=Marshal.StringToHGlobalAnsi(ip);userPtr=Marshal.StringToHGlobalAnsi(user);passPtr=Marshal.StringToHGlobalAnsi(pass);
            p=Zero(52);Marshal.WriteIntPtr(p,0,ipPtr);Marshal.WriteInt32(p,4,9000);Marshal.WriteIntPtr(p,8,userPtr);Marshal.WriteIntPtr(p,12,passPtr);
            Marshal.WriteInt32(p,20,0x671);Marshal.WriteIntPtr(p,32,Marshal.GetFunctionPointerForDelegate(message));Marshal.WriteIntPtr(p,40,Marshal.GetFunctionPointerForDelegate(status));
            conn=RSNetConnectionStartEx(p);if(conn==IntPtr.Zero)return 3;
            info=Zero(328);Stopwatch t=Stopwatch.StartNew();bool ready=false;
            while(t.ElapsedMilliseconds<18000&&Interlocked.CompareExchange(ref stop,0,0)==0){
                if(RSNetGetDevInfo(conn,info,328)!=0){for(int i=0;i<328;i++)if(Marshal.ReadByte(info,i)!=0){ready=true;break;}}
                if(ready)break;Thread.Sleep(250);
            }
            if(!ready)return 4;
            q=Zero(44);Marshal.WriteInt32(q,0,ch-1);Marshal.WriteByte(q,4,(byte)stream);Marshal.WriteInt32(q,12,1);Marshal.WriteIntPtr(q,16,Marshal.GetFunctionPointerForDelegate(frame));Marshal.WriteInt32(q,28,0x671);
            preview=RSNetStartPreview(conn,q);if(preview==IntPtr.Zero)return 5;
            while(Interlocked.CompareExchange(ref stop,0,0)==0){
                byte[] packet;
                if(queue.TryTake(out packet,250)){writer.Write(packet.Length);writer.Write(packet);writer.Flush();}
            }
            return overflow!=0?15:0;
        }finally{
            Interlocked.Exchange(ref stop,1);
            if(preview!=IntPtr.Zero&&conn!=IntPtr.Zero)RSNetStopPreview(conn,ref preview);
            if(conn!=IntPtr.Zero)RSNetConnectionStop(ref conn);
            if(init)RSNetRelease();
            if(passPtr!=IntPtr.Zero)Marshal.ZeroFreeGlobalAllocAnsi(passPtr);
            foreach(IntPtr ptr in new[]{p,q,info,ipPtr,userPtr})if(ptr!=IntPtr.Zero)Marshal.FreeHGlobal(ptr);
            SetDllDirectory(null);GC.KeepAlive(status);GC.KeepAlive(message);GC.KeepAlive(frame);
        }
    }
}
