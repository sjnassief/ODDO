#!/usr/bin/env python3
"""Generate the premium Arabic CareerBook System sales portfolio."""
from pathlib import Path
from PIL import Image
from reportlab.lib.colors import HexColor, Color, white
from reportlab.lib.pagesizes import A4
from reportlab.lib.utils import ImageReader
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont, shapeStr, ShapedStr
from reportlab.pdfgen import canvas

ROOT = Path(__file__).resolve().parents[1]
ASSETS = ROOT / "portfolio/assets"
OUT = ROOT / "portfolio/output/CareerBook-System-Portfolio-AR.pdf"
LOGO_LIGHT = ROOT / "custom_addons/careerbook_theme/static/src/img/cb_wordmark_light.png"
LOGO_DARK = ROOT / "custom_addons/careerbook_theme/static/src/img/cb_wordmark.png"
W, H = A4

NAVY = HexColor("#002244"); DARK = HexColor("#001530"); NAVY2 = HexColor("#033159")
TEAL = HexColor("#00BFA5"); TEAL_D = HexColor("#008F7C"); PALE = HexColor("#E8FAF7")
OFF = HexColor("#FAFAFA"); LIGHT = HexColor("#EEF3F8"); LINE = HexColor("#DCE6EF")
GRAY = HexColor("#526371"); TEXT = HexColor("#2A3540"); RED = HexColor("#E14337")
GREEN = HexColor("#12B76A"); AMBER = HexColor("#F2A413")

for name, file in [
    ("Tajawal", "Tajawal-Regular.ttf"), ("TajawalMed", "Tajawal-Medium.ttf"),
    ("TajawalBold", "Tajawal-Bold.ttf"), ("TajawalX", "Tajawal-ExtraBold.ttf"),
    ("Saira", "saira-latin-400-normal.ttf"), ("SairaBold", "saira-latin-700-normal.ttf")]:
    pdfmetrics.registerFont(TTFont(name, ASSETS / file))


def rr(c,x,y,w,h,r=8,fill=white,stroke=None,sw=.7):
    c.saveState(); c.setFillColor(fill); c.setLineWidth(sw)
    c.setStrokeColor(stroke or fill); c.roundRect(x,y,w,h,r,fill=1,stroke=1 if stroke else 0); c.restoreState()

def ln(c,x1,y1,x2,y2,color=LINE,sw=1):
    c.saveState();c.setStrokeColor(color);c.setLineWidth(sw);c.line(x1,y1,x2,y2);c.restoreState()

def shaped_width(text,font,size):
    shaped=shapeStr(text,font,size,force=True)
    return sum(g.x_advance for g in shaped.__shapeData__)*size/1000

def rtl(c,text,x,y,size=10,font="Tajawal",color=TEXT):
    # HarfBuzz emits a correctly joined visual Arabic glyph run.
    shaped=shapeStr(text,font,size,force=True)
    width=sum(g.x_advance for g in shaped.__shapeData__)*size/1000
    c.setFillColor(color);c.setFont(font,size);c.drawString(x-width,y,shaped)

def ltr(c,text,x,y,size=9,font="Saira",color=TEXT):
    c.setFillColor(color);c.setFont(font,size);c.drawString(x,y,text)

def wrap(text,font,size,width):
    words=text.split(); lines=[]; current=""
    for word in words:
        candidate=word if not current else current+" "+word
        if shaped_width(candidate,font,size)<=width: current=candidate
        else:
            if current:lines.append(current)
            current=word
    if current:lines.append(current)
    return lines

def para(c,text,x,y,width,size=9,leading=16,font="Tajawal",color=TEXT,max_lines=None):
    lines=wrap(text,font,size,width)
    if max_lines:lines=lines[:max_lines]
    for i,s in enumerate(lines):rtl(c,s,x,y-i*leading,size,font,color)
    return y-len(lines)*leading

def image_cover(c,path,x,y,w,h,overlay=None):
    im=Image.open(path).convert("RGB");scale=max(w/im.width,h/im.height)
    nw,nh=int(im.width*scale),int(im.height*scale);im=im.resize((nw,nh),Image.Resampling.LANCZOS)
    im=im.crop(((nw-int(w))//2,(nh-int(h))//2,(nw+int(w))//2,(nh+int(h))//2))
    c.drawImage(ImageReader(im),x,y,w,h,mask="auto")
    if overlay:
        c.saveState();c.setFillColor(overlay[0]);c.setFillAlpha(overlay[1]);c.rect(x,y,w,h,fill=1,stroke=0);c.restoreState()

def logo(c,light=False,x=36,y=H-50,w=112):
    p=LOGO_LIGHT if light else LOGO_DARK;im=Image.open(p);h=w*im.height/im.width
    c.drawImage(str(p),x,y,w,h,mask="auto")

def footer(c,n,dark=False,total=9):
    col=Color(1,1,1,.48) if dark else HexColor("#91A0AC")
    if not dark:ln(c,36,28,W-36,28,LINE,.5)
    ltr(c,"careerbookpro.com",36,14,7,"Saira",col)
    ltr(c,f"{n:02d} / {total:02d}",W-83,14,7,"Saira",col)
    rtl(c,"كاريير بوك سيستم",W-92,14,7,"Tajawal",col)

def header(c,label,n,dark=False):
    logo(c,dark,36,H-48,106)
    rr(c,W-132,H-49,96,24,12,Color(0,191/255,165/255,.13) if dark else PALE)
    rtl(c,label,W-49,H-41,7.2,"TajawalBold",TEAL if dark else TEAL_D)
    footer(c,n,dark)

def heading(c,kicker,title,sub=None,y=H-94):
    rtl(c,kicker,W-36,y,8.5,"TajawalBold",TEAL_D)
    lines=wrap(title,"TajawalX",24,520)
    for i,s in enumerate(lines):rtl(c,s,W-36,y-30-i*31,24,"TajawalX",NAVY)
    yy=y-30-len(lines)*31
    if sub:yy=para(c,sub,W-36,yy-2,510,9.5,17,"Tajawal",GRAY,3)
    return yy

def check(c,x,y,color=TEAL):
    c.saveState();c.setStrokeColor(color);c.setLineWidth(1.8);c.line(x-5,y,x-1,y-4);c.line(x-1,y-4,x+6,y+5);c.restoreState()

def pill(c,text,x,y,w,fill=PALE,color=TEAL_D):
    rr(c,x,y,w,24,12,fill);rtl(c,text,x+w-10,y+7,7.2,"TajawalBold",color)

# ------------------------------------------------------------------ devices

def desktop(c,x,y,w,h,screen="overview"):
    rr(c,x,y+18,w,h-18,10,DARK)
    sx,sy,sw,sh=x+6,y+25,w-12,h-31;rr(c,sx,sy,sw,sh,5,OFF)
    c.setFillColor(NAVY);c.rect(sx,sy+sh-23,sw,23,fill=1,stroke=0)
    c.drawImage(str(LOGO_LIGHT),sx+9,sy+sh-17,62,10,mask="auto")
    c.setFillColor(TEAL);c.circle(sx+sw-13,sy+sh-11,3.5,fill=1,stroke=0)
    c.setFillColor(LIGHT);c.rect(sx+sw-50,sy,50,sh-23,fill=1,stroke=0)
    menus=["الرئيسية","المبيعات","المخزون","الحسابات","التقارير"]
    for i,m in enumerate(menus):
        yy=sy+sh-42-i*19
        if i==0:rr(c,sx+sw-46,yy-6,42,15,4,PALE)
        rtl(c,m,sx+sw-8,yy,4.3,"TajawalBold",NAVY if i==0 else GRAY)
    right=sx+sw-61; left=sx+8
    if screen=="overview":
        rtl(c,"لوحة الإدارة",right,sy+sh-42,7,"TajawalBold",NAVY)
        cw=(right-left-10)/3
        for i,(v,l,col) in enumerate([("89%","التحصيل",GREEN),("342","الطلبات",NAVY),("1.24M","المبيعات",TEAL)]):
            # Lay KPI columns left-to-right inside the screen bounds. The former
            # right-origin calculation shifted the last card outside the monitor.
            xx=left+i*(cw+5);rr(c,xx,sy+sh-73,cw,24,4,white,LINE,.35)
            ltr(c,v,xx+5,sy+sh-59,6.3,"SairaBold",col);rtl(c,l,xx+cw-5,sy+sh-69,3.7,"Tajawal",GRAY)
        rr(c,left,sy+10,right-left,sh-92,4,white,LINE,.35)
        vals=[.22,.34,.29,.53,.47,.72,.66,.88];pts=[];cw2=right-left-18;ch=sh-116
        for i,v in enumerate(vals):pts.append((left+9+i*cw2/7,sy+19+v*ch))
        for j in range(3):ln(c,left+7,sy+22+j*ch/3,right-7,sy+22+j*ch/3,LINE,.3)
        c.setStrokeColor(TEAL);c.setLineWidth(1.7);p=c.beginPath();p.moveTo(*pts[0])
        for pt in pts[1:]:p.lineTo(*pt)
        c.drawPath(p,stroke=1,fill=0)
    else:
        rtl(c,"نقطة البيع",right,sy+sh-42,7,"TajawalBold",NAVY)
        for i in range(6):
            col=i%3;row=i//3;xx=left+col*44;yy=sy+sh-85-row*40
            rr(c,xx,yy,38,34,4,white,LINE,.3);c.setFillColor([PALE,LIGHT,HexColor("#FFF4DF")][col]);c.circle(xx+19,yy+21,6,fill=1,stroke=0)
            rtl(c,["صنف أ","صنف ب","صنف ج"][col],xx+33,yy+7,3.6,"Tajawal",GRAY)
        rr(c,right-74,sy+10,74,sh-59,5,LIGHT);rtl(c,"الطلب الحالي",right-7,sy+sh-66,4.8,"TajawalBold",NAVY)
        rr(c,right-66,sy+17,57,18,9,TEAL);rtl(c,"إتمام الدفع",right-18,sy+23,4.4,"TajawalBold",NAVY)
    c.setFillColor(HexColor("#B9C4CD"));c.rect(x+w*.47,y+6,w*.06,12,fill=1,stroke=0);c.roundRect(x+w*.38,y,w*.24,6,3,fill=1,stroke=0)

def phone(c,x,y,w,h,screen="crm"):
    rr(c,x,y,w,h,13,DARK);rr(c,x+5,y+7,w-10,h-14,9,OFF)
    c.setFillColor(NAVY);c.roundRect(x+5,y+h-34,w-10,27,9,fill=1,stroke=0);c.rect(x+5,y+h-34,w-10,12,fill=1,stroke=0)
    c.setFillColor(HexColor("#9FB0BD"));c.roundRect(x+w*.38,y+h-10,w*.24,2,1,fill=1,stroke=0)
    title="فرص المبيعات" if screen=="crm" else "تنبيهات المخزون";rtl(c,title,x+w-13,y+h-27,5.2,"TajawalBold",white)
    items=[("شركة النور","عرض سعر",TEAL),("دلتا للتجارة","متابعة",AMBER),("مؤسسة الأمل","جديد",NAVY2)] if screen=="crm" else [("صنف 104","3 متاح",RED),("صنف 221","8 متاح",AMBER),("صنف 087","24 متاح",GREEN)]
    for i,(a,b,col) in enumerate(items):
        yy=y+h-80-i*39;rr(c,x+10,yy,w-20,31,5,white,LINE,.35);c.setFillColor(col);c.circle(x+w-19,yy+16,4,fill=1,stroke=0)
        rtl(c,a,x+w-29,yy+17,4.7,"TajawalBold",NAVY);rtl(c,b,x+w-29,yy+7,3.8,"Tajawal",GRAY)
    rr(c,x+12,y+17,w-24,22,11,TEAL);rtl(c,"فتح التفاصيل",x+w-22,y+24,4.7,"TajawalBold",NAVY)

# ------------------------------------------------------------------ high-fidelity product screens

def app_chrome(c,x,y,w,h,title,menus):
    rr(c,x,y,w,h,7,white,LINE,.5)
    c.setFillColor(NAVY);c.roundRect(x,y+h-27,w,27,7,fill=1,stroke=0);c.rect(x,y+h-10,w,10,fill=1,stroke=0)
    # app grid mark + title
    for r in range(3):
        for col in range(3):
            c.setFillColor(white);c.rect(x+9+col*4,y+h-17-r*4,2.3,2.3,fill=1,stroke=0)
    ltr(c,title,x+25,y+h-18,7.2,"SairaBold",white)
    xx=x+25+pdfmetrics.stringWidth(title,"SairaBold",7.2)+15
    for m in menus:
        ltr(c,m,xx,y+h-18,5.3,"Saira",Color(1,1,1,.72));xx+=pdfmetrics.stringWidth(m,"Saira",5.3)+17
    c.setFillColor(TEAL);c.rect(x+24,y+h-25,40,1.5,fill=1,stroke=0)
    c.setFillColor(Color(1,1,1,.8));c.circle(x+w-23,y+h-14,3.3,fill=1,stroke=0)
    rr(c,x+w-14,y+h-22,10,15,4,HexColor("#B85C16"));ltr(c,"S",x+w-11.5,y+h-18,5,"SairaBold",white)
    return x+8,y+8,w-16,h-42

def ui_analytics(c,x,y,w,h):
    bx,by,bw,bh=app_chrome(c,x,y,w,h,"Analytics",["Dashboard"])
    ltr(c,"Business Analytics",bx+2,by+bh-12,7.2,"SairaBold",NAVY)
    ltr(c,"Last 30 days",bx+bw-65,by+bh-12,4.8,"Saira",GRAY)
    tabs=["Overview","Sales","Products","Customers","Purchasing","Inventory","Finance","POS"]
    tx=bx+2
    for i,t in enumerate(tabs):
        ltr(c,t,tx,by+bh-30,4.2,"SairaBold" if i==0 else "Saira",NAVY if i==0 else GRAY);tx+=pdfmetrics.stringWidth(t,"Saira",4.2)+14
    ln(c,bx,by+bh-36,bx+bw,by+bh-36,LINE,.5)
    kpis=[("REVENUE","$ 1.24M"),("INVOICES","186"),("AVG INVOICE","$ 6,667"),("ACTIVE CUSTOMERS","74"),("OVERDUE","$ 92K"),("PURCHASE SPEND","$ 710K")]
    gap=5;kw=(bw-gap*5)/6
    for i,(lab,val) in enumerate(kpis):
        xx=bx+i*(kw+gap);rr(c,xx,by+bh-79,kw,35,4,OFF,LINE,.35);ltr(c,lab,xx+5,by+bh-56,3.3,"SairaBold",GRAY);ltr(c,val,xx+5,by+bh-70,6.8,"SairaBold",NAVY)
    chartw=bw*.67;rr(c,bx,by,chartw,bh-88,4,white,LINE,.35);ltr(c,"Revenue vs purchase spend",bx+7,by+bh-101,5.2,"SairaBold",NAVY)
    # chart grid and two lines
    gy=by+13;gh=bh-125
    for j in range(4):ln(c,bx+15,gy+j*gh/3,bx+chartw-8,gy+j*gh/3,LINE,.3)
    vals=[.18,.31,.28,.48,.44,.67,.61,.79,.74,.91];vals2=[.12,.22,.20,.34,.31,.45,.43,.51,.49,.58]
    for arr,col in [(vals,TEAL),(vals2,HexColor("#E94F72"))]:
        pts=[(bx+18+i*(chartw-31)/(len(arr)-1),gy+v*gh) for i,v in enumerate(arr)]
        c.setStrokeColor(col);c.setLineWidth(1.5);p=c.beginPath();p.moveTo(*pts[0])
        for pt in pts[1:]:p.lineTo(*pt)
        c.drawPath(p,stroke=1,fill=0)
    side_x=bx+chartw+6;rr(c,side_x,by,bw-chartw-6,bh-88,4,white,LINE,.35);ltr(c,"Revenue concentration",side_x+7,by+bh-101,5,"SairaBold",NAVY)
    rr(c,side_x+7,by+47,bw-chartw-20,43,4,LIGHT);ltr(c,"41.8%",side_x+28,by+70,12,"SairaBold",NAVY);ltr(c,"TOP 5 CUSTOMERS",side_x+25,by+56,3.7,"Saira",GRAY)
    for i,(n,v) in enumerate([("Largest customer","13.2%"),("Top 10","56.4%"),("Active customers","74")]):
        yy=by+34-i*12;ltr(c,n,side_x+7,yy,3.6,"Saira",GRAY);ltr(c,v,side_x+bw-chartw-28,yy,3.8,"SairaBold",NAVY)

def ui_accounting(c,x,y,w,h):
    bx,by,bw,bh=app_chrome(c,x,y,w,h,"Accounting",["Reports","Entries","Configuration"])
    ltr(c,"Balance Sheet",bx+2,by+bh-12,7,"SairaBold",NAVY)
    ltr(c,"Balance Sheet   Profit and Loss   Trial Balance   General Ledger   Aged Receivable",bx+2,by+bh-29,4.2,"Saira",GRAY)
    ln(c,bx,by+bh-36,bx+bw,by+bh-36,LINE,.5)
    rows=[("ASSETS","",True),("Bank and Cash","EGP 842,500",False),("Current Assets","EGP 1,310,000",False),("LIABILITIES","",True),("Current Liabilities","EGP 476,000",False),("EQUITY","EGP 1,676,500",True)]
    for i,(a,v,strong) in enumerate(rows):
        yy=by+bh-53-i*16
        if strong:c.setFillColor(LIGHT);c.rect(bx,yy-5,bw,14,fill=1,stroke=0)
        ltr(c,a,bx+6,yy,4.5,"SairaBold" if strong else "Saira",NAVY if strong else TEXT)
        if v:ltr(c,v,bx+bw-66,yy,4.5,"SairaBold",NAVY)
        ln(c,bx,yy-7,bx+bw,yy-7,LINE,.3)

def ui_crm(c,x,y,w,h):
    bx,by,bw,bh=app_chrome(c,x,y,w,h,"CRM",["Sales","Reporting","Configuration"])
    ltr(c,"Pipeline",bx+2,by+bh-12,7,"SairaBold",NAVY)
    stages=[("NEW",TEAL),("QUALIFIED",NAVY2),("PROPOSAL",AMBER),("WON",GREEN)];gap=5;cw=(bw-gap*3)/4
    cards=[["Cairo Retail Group","Nile Foods"],["Gulf Medical","Delta Trading"],["Al Noor Contracting"],["Horizon Services"]]
    for i,(st,col) in enumerate(stages):
        xx=bx+i*(cw+gap);ltr(c,st,xx+3,by+bh-31,4.1,"SairaBold",col);ln(c,xx,by+bh-37,xx+cw,by+bh-37,LINE,.4)
        for j,name in enumerate(cards[i]):
            yy=by+bh-69-j*43;rr(c,xx,yy,cw,34,4,white,LINE,.35);c.setFillColor(col);c.rect(xx,yy,2.5,34,fill=1,stroke=0)
            ltr(c,name,xx+7,yy+21,4.2,"SairaBold",NAVY);ltr(c,["EGP 85,000","EGP 142,000","SAR 64,000","EGP 210,000"][min(i+j,3)],xx+7,yy+10,4,"Saira",GRAY)

def ui_inventory(c,x,y,w,h):
    bx,by,bw,bh=app_chrome(c,x,y,w,h,"Inventory",["Overview","Operations","Products","Reporting"])
    ltr(c,"Inventory Overview",bx+2,by+bh-12,6.5,"SairaBold",NAVY)
    titles=[("Receipts","12 To Process",TEAL),("Delivery Orders","8 To Process",TEAL),("PoS Orders","26 Today",RED),("Manufacturing","4 To Process",AMBER)]
    gap=5;cw=(bw-gap*3)/4
    for i,(a,b,col) in enumerate(titles):
        xx=bx+i*(cw+gap);rr(c,xx,by+bh-78,cw,49,4,white,LINE,.35);c.setFillColor(col);c.rect(xx,by+bh-78,2.5,49,fill=1,stroke=0);ltr(c,a,xx+7,by+bh-44,4.3,"SairaBold",TEAL_D);rr(c,xx+7,by+bh-69,cw-14,16,4,col);ltr(c,b,xx+11,by+bh-64,4,"SairaBold",white)
    for i,(lab,v,col) in enumerate([("LOW STOCK","9",RED),("STOCK VALUE","EGP 2.8M",NAVY),("ON-TIME DELIVERY","94%",GREEN)]):
        xx=bx+i*(bw/3);ltr(c,lab,xx+5,by+26,3.7,"SairaBold",GRAY);ltr(c,v,xx+5,by+10,7,"SairaBold",col)

def ui_pos(c,x,y,w,h):
    bx,by,bw,bh=app_chrome(c,x,y,w,h,"Point of Sale",[])
    split=bx+bw*.42;c.setFillColor(OFF);c.rect(bx,by,split-bx,bh,fill=1,stroke=0);c.setFillColor(LIGHT);c.rect(split,by,bx+bw-split,bh,fill=1,stroke=0)
    # receipt
    ltr(c,"Current Order",bx+8,by+bh-15,5.5,"SairaBold",NAVY)
    for i,(n,q,v) in enumerate([("Premium Coffee","2","EGP 170"),("Gift Box","1","EGP 320"),("Delivery","1","EGP 45")]):
        yy=by+bh-37-i*18;ltr(c,n,bx+8,yy,4.2,"Saira",TEXT);ltr(c,q,bx+105,yy,4.2,"Saira",GRAY);ltr(c,v,bx+130,yy,4.2,"SairaBold",NAVY);ln(c,bx+7,yy-5,split-7,yy-5,LINE,.3)
    ltr(c,"TOTAL",bx+8,by+29,4.3,"SairaBold",GRAY);ltr(c,"EGP 535",bx+91,by+28,7,"SairaBold",NAVY);rr(c,bx+7,by+6,split-bx-14,17,4,TEAL);ltr(c,"PAYMENT",bx+50,by+11,5,"SairaBold",NAVY)
    # product tiles
    for i,(n,p) in enumerate([("Coffee","85"),("Gift Box","320"),("Notebook","110"),("Consultation","500"),("Delivery","45"),("Membership","750")]):
        col=i%3;row=i//3;tw=(bx+bw-split-20)/3;xx=split+6+col*(tw+4);yy=by+bh-47-row*47;rr(c,xx,yy,tw,39,4,white,LINE,.3);c.setFillColor([PALE,HexColor("#FFF4DF"),LIGHT][col]);c.circle(xx+tw/2,yy+25,6,fill=1,stroke=0);ltr(c,n,xx+4,yy+12,3.7,"SairaBold",NAVY);ltr(c,"EGP "+p,xx+4,yy+4,3.4,"Saira",GRAY)

# ------------------------------------------------------------------ pages

def page1(c):
    # Clean outcome-led cover: strict zones prevent text/image collisions.
    c.setFillColor(NAVY);c.rect(0,0,W,H,fill=1,stroke=0)
    c.setFillColor(TEAL);c.rect(0,0,10,H,fill=1,stroke=0)
    logo(c,True,36,H-56,126)
    rr(c,W-181,H-61,145,25,12,Color(0,191/255,165/255,.17))
    rtl(c,"نظام أعمال متكامل",W-49,H-52,7.5,"TajawalBold",TEAL)

    # Right photo panel, completely separate from copy.
    rr(c,357,548,202,194,14,white)
    image_cover(c,ASSETS/"arab-gulf-team.jpg",364,555,188,180,None)
    c.setFillColor(TEAL);c.rect(364,555,188,7,fill=1,stroke=0)

    # Left commercial proposition.
    rtl(c,"كل قسم يعمل.",326,696,24,"TajawalX",white)
    rtl(c,"كل رقم متصل.",326,655,24,"TajawalX",TEAL)
    rtl(c,"كل قرار أسرع.",326,614,24,"TajawalX",white)
    para(c,"من أول فرصة بيع حتى الفاتورة والتحصيل — نظام واحد يجمع تشغيل شركتك ويعرض الحقيقة بوضوح.",326,566,275,9.6,18,"TajawalMed",Color(1,1,1,.76),5)

    # One strong financial proof in an isolated zone.
    rr(c,36,458,290,76,12,HexColor("#0B3156"),Color(1,1,1,.10),.5)
    ltr(c,"70%",55,480,29,"SairaBold",TEAL)
    rtl(c,"تكلفة سنوية أقل حتى",306,501,9.4,"TajawalX",white)
    rtl(c,"مقارنة بأنظمة مؤسسية كبرى*",306,477,6.8,"Tajawal",Color(1,1,1,.55))

    # Product proof in its own full-width panel.
    rr(c,36,171,W-72,247,14,HexColor("#0B3156"),Color(1,1,1,.10),.5)
    desktop(c,54,204,315,186,"overview")
    rtl(c,"من البيع إلى التحصيل",W-56,379,10.2,"TajawalX",white)
    outcomes=[("إدخال مرة واحدة","لا تكرار بين الأقسام"),("مخزون مضبوط","لا بيع فوق المتاح"),("أرقام لحظية","قرار بدون انتظار")]
    for i,(h,b) in enumerate(outcomes):
        yy=338-i*54
        c.setFillColor(TEAL);c.circle(W-65,yy+4,4,fill=1,stroke=0)
        rtl(c,h,W-78,yy,8,"TajawalBold",white)
        rtl(c,b,W-78,yy-18,6.2,"Tajawal",Color(1,1,1,.55))

    # CTA and trust line are separated below the product panel.
    rr(c,W-250,93,214,48,24,TEAL)
    rtl(c,"اطلب ديمو على شغل شركتك",W-57,108,9.7,"TajawalX",NAVY)
    c.linkURL("mailto:info@careerbookpro.com?subject=طلب%20ديمو%20CareerBook%20System",(W-250,93,W-36,141),relative=0)
    ltr(c,"info@careerbookpro.com",36,112,8.2,"Saira",Color(1,1,1,.70))
    rtl(c,"عربي • سحابي أو داخل الشركة • قابل للتخصيص",W-36,65,7.3,"TajawalBold",white)
    rtl(c,"* تختلف نسبة الوفر حسب عدد المستخدمين والتطبيقات ونطاق المشروع.",W-36,43,6.2,"Tajawal",Color(1,1,1,.45))
    footer(c,1,True)

def page2(c):
    c.setFillColor(OFF);c.rect(0,0,W,H,fill=1,stroke=0);header(c,"القيمة التجارية",2)
    heading(c,"المشكلة ليست في الناس — بل في تشتت الأدوات","كل برنامج منفصل يضيف خطوة يدوية… وكل خطوة يدوية تضيف تكلفة وخطرًا.")
    # RTL transformation: start at the right, outcome at the left
    rr(c,327,330,232,290,12,white,LINE);rtl(c,"قبل النظام",536,588,12,"TajawalX",NAVY)
    before=[("أرقام مختلفة","كل قسم لديه نسخة مختلفة من الحقيقة."),("متابعة يدوية","مكالمات ورسائل فقط لمعرفة أين وصل الطلب."),("خطأ يُكتشف متأخرًا","بيع زائد، فاتورة ناقصة أو تحصيل منسي."),("قرار بلا توقيت","التقرير يصل بعد ضياع فرصة التصرف.")]
    for i,(h,b) in enumerate(before):
        yy=540-i*61;c.setFillColor(HexColor("#FFF0EE"));c.circle(526,yy+3,10,fill=1,stroke=0);ltr(c,"×",522,yy-1,10,"SairaBold",RED)
        rtl(c,h,503,yy+3,8.5,"TajawalBold",NAVY);para(c,b,503,yy-15,158,7.2,12,"Tajawal",GRAY,2)
    # arrow points LEFT: Arabic reading flow
    c.setStrokeColor(TEAL);c.setLineWidth(3);c.line(313,472,281,472);c.line(281,472,291,480);c.line(281,472,291,464)
    rr(c,36,330,232,290,12,NAVY);rtl(c,"مع كاريير بوك",245,588,12,"TajawalX",white)
    after=[("المعلومة مرة واحدة","تتحرك تلقائيًا بين البيع والمخزون والحسابات."),("تدفق واضح","كل خطوة لها مسؤول وحالة وإجراء تالٍ."),("حماية قبل الخسارة","النظام يمنع الخطأ أو ينبهك وقت حدوثه."),("رؤية في نفس اللحظة","الإدارة ترى الأداء والمخاطر بدون انتظار.")]
    for i,(h,b) in enumerate(after):
        yy=540-i*61;c.setFillColor(Color(0,191/255,165/255,.17));c.circle(235,yy+3,10,fill=1,stroke=0);check(c,235,yy+3,TEAL)
        rtl(c,h,212,yy+3,8.5,"TajawalBold",white);para(c,b,212,yy-15,158,7.2,12,"Tajawal",Color(1,1,1,.65),2)
    rtl(c,"النتيجة التي تشتريها فعليًا",W-36,286,10,"TajawalBold",TEAL_D)
    benefits=[("وقت أقل","في الإدخال والبحث والمراجعة"),("هدر أقل","من الأخطاء والبيع العشوائي"),("تحصيل أسرع","لأن المتابعة لا تضيع"),("قرار أوضح","من بيانات حية ومترابطة")]
    for i,(h,b) in enumerate(benefits):
        x=W-156-i*130;rr(c,x,112,120,128,9,white,LINE)
        rtl(c,f"0{i+1}",x+102,207,7,"SairaBold",TEAL_D);rtl(c,h,x+102,173,10,"TajawalX",NAVY);para(c,b,x+102,149,90,7.2,12,"Tajawal",GRAY,3)

def page3(c):
    c.setFillColor(white);c.rect(0,0,W,H,fill=1,stroke=0);header(c,"مزايا تصنع الفرق",3)
    heading(c,"مزايا تُقاس بنتيجتها — لا بعددها","كل ميزة تغلق فجوة تكلف الشركة وقتًا أو مالًا أو فرصة بيع.")
    features=[
        ("01","لا تَبِع مخزونًا غير موجود","منع البيع الزائد لحظة إدخال الكمية — في المبيعات والفواتير والتسليم ونقطة البيع.","يحمي الإيراد وثقة العميل"),
        ("02","استمر في البيع عند انقطاع الإنترنت","نقطة البيع تواصل العمل، تحفظ الطلبات، وتزامن تلقائيًا عند عودة الاتصال.","لا طوابير ولا مبيعات ضائعة"),
        ("03","أدخل البيانات مرة واحدة","عملية البيع تحرك المخزون، تنشئ الفاتورة، وتغذي الحسابات بدون إعادة كتابة.","شغل أقل ومطابقة أسرع"),
        ("04","اعرف ماذا يحدث الآن","لوحات للإيراد والتحصيل والمخزون والربحية والمخاطر — لا تقارير متأخرة.","قرار مبني على الحقيقة"),
        ("05","نام وأنت مطمئن على بياناتك","نسخ مجدول للداتا والملفات، تدوير تلقائي، سجل تدقيق وتنبيه عند الفشل.","استمرارية أعمال حقيقية"),
        ("06","امتلك منصة تنمو معك","أساس مفتوح، بياناتك لك، تشغيل سحابي أو داخل الشركة، وإضافات حسب نمو أعمالك.","لا احتجاز ولا قالب جامد")]
    for i,(num,h,b,outcome) in enumerate(features):
        col=i%2;row=i//2;x=306 if col==0 else 36;y=481-row*140
        rr(c,x,y,253,121,10,OFF,LINE)
        rr(c,x+205,y+77,31,27,7,NAVY if i in [0,3,5] else PALE)
        ltr(c,num,x+211,y+86,7,"SairaBold",white if i in [0,3,5] else TEAL_D)
        rtl(c,h,x+235,y+62,9.1,"TajawalX",NAVY);para(c,b,x+235,y+42,215,7.1,12,"Tajawal",GRAY,3)
        rtl(c,outcome,x+235,y+8,6.7,"TajawalBold",TEAL_D)
    rr(c,36,62,W-72,47,23,NAVY);rtl(c,"هذه ليست إضافات تجميلية — كل واحدة منها صُممت لإغلاق تكلفة يومية حقيقية.",W-56,78,8.5,"TajawalBold",white)

def page4(c):
    c.setFillColor(OFF);c.rect(0,0,W,H,fill=1,stroke=0);header(c,"منظومة واحدة",4)
    heading(c,"كل ما يدير الشركة — متصل في مكان واحد","ابدأ بما تحتاجه اليوم، وأضف الموديولات عندما يكبر التشغيل.")
    # Business streams ordered from right to left
    groups=[
        ("المبيعات والعملاء",TEAL,["CRM","عروض الأسعار","المبيعات","نقاط البيع","الولاء","المتجر الإلكتروني"]),
        ("المال والإدارة",NAVY,["الفواتير","الحسابات","الضرائب","المصروفات","التحصيل","التقارير المالية"]),
        ("التشغيل وسلسلة الإمداد",TEAL,["المخزون","المشتريات","التصنيع","الصيانة","الخدمة الميدانية","الأسطول"]),
        ("الأفراد والنمو",NAVY,["الموظفون","الحضور","الإجازات","التوظيف","المشروعات","التدريب الإلكتروني"])]
    ys=[531,407,283,159]
    for idx,(name,col,items) in enumerate(groups):
        y=ys[idx];rr(c,36,y,W-72,103,10,white,LINE)
        rr(c,W-173,y+15,121,73,9,col);rtl(c,name,W-66,y+53,9,"TajawalX",white)
        # chips fill from right to left
        start=W-191;chipw=104
        for j,item in enumerate(items):
            xx=start-(j%3)*(chipw+8);yy=y+55-(j//3)*37
            rr(c,xx-chipw,yy,chipw,27,13,PALE if col==TEAL else LIGHT)
            rtl(c,item,xx-10,yy+9,6.8,"TajawalBold",NAVY)
    rr(c,36,62,W-72,66,11,NAVY)
    rtl(c,"ولأن كل نشاط تجاري مختلف… النظام لا يتوقف عند هذه القائمة.",W-55,101,9.7,"TajawalX",TEAL)
    rtl(c,"شاشات، موافقات، تقارير، مستندات وربط مع أنظمة أخرى — مخصصة حسب قطاعك وطريقة شغلك.",W-55,79,7.8,"Tajawal",white)

def page5(c):
    c.setFillColor(white);c.rect(0,0,W,H,fill=1,stroke=0);header(c,"شاشات حقيقية — الإدارة",5)
    heading(c,"حوّل البيانات إلى قرار — لا إلى ملفات جديدة","لوحة واحدة تربط حركة البيع والمخزون والحسابات بمؤشرات قابلة للتنفيذ.")
    ui_analytics(c,36,344,W-72,286)
    rr(c,36,91,310,220,11,OFF,LINE);ui_accounting(c,49,116,284,169)
    para(c,"حسابات يفهمها المدير والمحاسب",540,278,170,9.2,15,"TajawalX",NAVY,2)
    para(c,"ميزانية، أرباح وخسائر، ميزان مراجعة، دفاتر وأعمار ديون — مع تصدير الملفات والوصول إلى القيد الأصلي.",540,237,170,7.8,14,"TajawalMed",GRAY,6)
    rtl(c,"والأرقام لا تعيش وحدها.",540,151,8.5,"TajawalBold",TEAL_D)
    para(c,"الفاتورة والمخزون والمشتريات ونقطة البيع تغذي نفس التقارير تلقائيًا.",540,127,170,7.6,13,"TajawalMed",GRAY,5)
    rr(c,36,53,W-72,27,13,NAVY);rtl(c,"صورة الإدارة: الإيراد، التحصيل، المخزون، الربحية والمخاطر — في نفس اللحظة.",W-55,62,7.7,"TajawalBold",white)

def page6(c):
    c.setFillColor(OFF);c.rect(0,0,W,H,fill=1,stroke=0);header(c,"شاشات حقيقية — التشغيل",6)
    heading(c,"من الفرصة إلى التحصيل — كل خطوة متصلة","الفرصة تتحول إلى طلب وتسليم وفاتورة وتحصيل — بدون إعادة إدخال أو متابعة ضائعة.")
    # CRM hero screen
    ui_crm(c,36,415,W-72,215)
    pill(c,"إدارة العملاء والمبيعات",W-189,381,153)
    # Operations screens
    ui_inventory(c,36,183,252,171);ui_pos(c,307,183,252,171)
    pill(c,"مخزون لحظي وحركة واضحة",36,150,156);pill(c,"نقطة بيع سريعة ومترابطة",307,150,156,LIGHT,NAVY)
    # value chain, explicitly RTL
    labels=["عميل وفرصة","عرض وطلب","تسليم ومخزون","فاتورة وتحصيل","تقارير الإدارة"]
    y=99
    for i,t in enumerate(labels):
        cx=W-72-i*112
        c.setFillColor(TEAL if i in [0,4] else NAVY);c.circle(cx,y,13,fill=1,stroke=0)
        rtl(c,str(i+1),cx+3,y-3,5.4,"TajawalBold",white);rtl(c,t,cx+35,y-29,6.5,"TajawalBold",NAVY)
        if i<4:ln(c,cx-16,y,cx-94,y,LINE,2.5)
    footer(c,6)

def page7(c):
    c.setFillColor(white);c.rect(0,0,W,H,fill=1,stroke=0);header(c,"لمن صُمم النظام؟",7)
    heading(c,"للشركات التي أصبح التشغيل فيها أكبر من الجداول","كل قطاع يبدأ من احتياج مختلف — والنظام يتشكل حول دورة العمل الحقيقية.")
    sectors=[
        ("التجزئة والجملة","فروع ونقاط بيع ومخزون حقيقي لا يحتمل التوقف.",["نقطة بيع تعمل دون إنترنت","مخزون متعدد المواقع","أسعار وولاء وعروض"]),
        ("التوزيع والتجارة","شراء وتخزين وتسليم وتحصيل في سلسلة واحدة.",["توافر لحظي","إعادة طلب تلقائية","متابعة المديونيات"]),
        ("التصنيع","من الخامات وأوامر التشغيل حتى تكلفة المنتج النهائي.",["قوائم مكونات","أوامر ومراكز عمل","تكلفة وصيانة"]),
        ("الخدمات والفرق الميدانية","الفني والمهمة والمعدة والعميل على نفس السجل.",["جدولة الفرق","تتبع التنفيذ","فوترة الزيارة"]),
        ("المقاولات والعقارات","مشروعات ومصروفات وموافقات ومستندات لا تضيع.",["تكلفة المشروع","صلاحيات واعتمادات","مستندات وتقارير"]),
        ("العيادات والتدريب والخدمات المهنية","عميل وموعد وخدمة وفاتورة ومتابعة من مكان واحد.",["إدارة عملاء ومواعيد","فواتير وتحصيل","بوابة وتدريب إلكتروني"])]
    for i,(name,desc,features) in enumerate(sectors):
        col=i%2;row=i//2;x=307 if col==0 else 36;y=465-row*145
        rr(c,x,y,252,127,10,OFF,LINE)
        c.setFillColor(TEAL if i in [0,3,4] else NAVY);c.roundRect(x+208,y+83,28,28,7,fill=1,stroke=0)
        ltr(c,str(i+1).zfill(2),x+214,y+92,6.5,"SairaBold",white)
        rtl(c,name,x+196,y+98,9.3,"TajawalX",NAVY)
        para(c,desc,x+232,y+72,210,7.1,12,"Tajawal",GRAY,3)
        for j,f in enumerate(features):
            yy=y+34-j*15;c.setFillColor(TEAL);c.circle(x+228,yy+2,2.3,fill=1,stroke=0);rtl(c,f,x+220,yy,6.4,"TajawalBold",NAVY)
    rr(c,36,58,W-72,63,11,NAVY)
    rtl(c,"لا ترى قطاعك؟ هنا يبدأ التخصيص الحقيقي.",W-55,95,9.6,"TajawalX",TEAL)
    rtl(c,"نربط الشاشات والموافقات والتقارير والمستندات بطريقة عمل شركتك — بدون كسر النظام أو حبس بياناتك.",W-55,73,7.4,"Tajawal",white)

def page8(c):
    c.setFillColor(OFF);c.rect(0,0,W,H,fill=1,stroke=0);header(c,"التنفيذ والتخصيص",8)
    heading(c,"لا نركّب برنامجًا ونمشي","نبدأ من طريقة شغلك، نجهز النظام، ندرب الفريق، ونظل معك بعد الإطلاق.")
    stages=[("01","نفهم التشغيل","جلسة مع الأشخاص الذين ينفذون العمل فعلًا."),("02","نحدد الفجوة","نضبط الجاهز أولًا ونخصص فقط ما يحتاج كودًا."),("03","نبني ونختبر","تهيئة، بيانات، صلاحيات واختبار سيناريوهات حقيقية."),("04","ندرب ونطلق","تدريب حسب الدور وإطلاق بخطة انتقال واضحة."),("05","نتابع ونطور","دعم وصيانة وتحسينات مع نمو الشركة.")]
    y=535
    for i,(n,h,b) in enumerate(stages):
        cx=W-71-i*112
        if i<4:ln(c,cx-18,y,cx-94,y,LINE,3)
        c.setFillColor(TEAL if i in [0,3,4] else NAVY);c.circle(cx,y,16,fill=1,stroke=0);ltr(c,n,cx-9,y-3,6.3,"SairaBold",white);rtl(c,h,cx+36,y-39,6.7,"TajawalBold",NAVY)
    for i,(n,h,b) in enumerate(stages):
        col=i%2;row=i//2;x=307 if col==0 else 36;y2=349-row*99
        if i==4:x=307
        rr(c,x,y2,252,82,9,white,LINE);ltr(c,n,x+16,y2+55,10,"SairaBold",TEAL);rtl(c,h,x+232,y2+56,8.8,"TajawalX",NAVY);para(c,b,x+232,y2+34,190,7.1,12,"Tajawal",GRAY,3)
    rr(c,36,61,W-72,89,11,NAVY)
    rtl(c,"تخصيص حقيقي للقطاع — وليس مجرد تغيير ألوان",W-55,119,10,"TajawalX",TEAL)
    rtl(c,"تجزئة • توزيع • تصنيع • مطاعم • مقاولات • عيادات • تدريب • عقارات • خدمات ميدانية",W-55,95,7.5,"TajawalBold",white)
    rtl(c,"ومع كل مشروع: تدريب مستخدمين، عقود صيانة، متابعة وتطوير مستمر عند الحاجة.",W-55,74,7.5,"Tajawal",Color(1,1,1,.72))

def page9(c):
    c.setFillColor(NAVY);c.rect(0,0,W,H,fill=1,stroke=0);header(c,"استثمار أذكى",9,True)
    c.saveState();c.setFillColor(TEAL);c.setFillAlpha(.08);c.circle(500,700,205,fill=1,stroke=0);c.restoreState()
    rtl(c,"نظام مؤسسي قوي.",W-36,H-125,25,"TajawalX",white)
    rtl(c,"بدون فاتورة اشتراك مؤسسية كل سنة.",W-36,H-163,23,"TajawalX",TEAL)
    para(c,"استثمر في تنفيذ يناسب شركتك، ثم حافظ على تشغيل سحابي بتكلفة واضحة وقابلة للتوقع.",W-36,H-202,510,9.7,18,"Tajawal",Color(1,1,1,.70),3)
    # Cost comparison visual — 100 baseline vs <=30 CareerBook.
    rr(c,36,415,250,170,12,white)
    rtl(c,"مقارنة التكلفة السنوية",267,554,10,"TajawalX",NAVY)
    rtl(c,"مؤشر نسبي حسب نطاق مماثل",267,533,6.7,"Tajawal",GRAY)
    # bars read right-to-left: major systems then CareerBook
    c.setFillColor(LIGHT);c.roundRect(190,449,54,66,7,fill=1,stroke=0);ltr(c,"100",202,485,10,"SairaBold",NAVY);rtl(c,"أنظمة كبرى",244,433,6,"TajawalBold",GRAY)
    c.setFillColor(TEAL);c.roundRect(83,449,54,29,7,fill=1,stroke=0);ltr(c,"30",98,459,10,"SairaBold",NAVY);rtl(c,"كاريير بوك",137,433,6,"TajawalBold",GRAY)
    rtl(c,"حتى 70% أقل",267,399,10,"TajawalX",TEAL_D)
    # Pricing cards
    rr(c,307,415,252,170,12,TEAL)
    rtl(c,"التنصيب — السنة الأولى",538,550,10,"TajawalX",NAVY);rtl(c,"يبدأ من",538,522,7.7,"Tajawal",NAVY2)
    ltr(c,"25,000",326,466,29,"SairaBold",NAVY);rtl(c,"جنيه",538,476,11,"TajawalX",NAVY)
    ln(c,326,451,539,451,Color(0,34/255,68/255,.18),.7)
    para(c,"السعر النهائي يتحدد حسب حجم المشروع والموديولات وعدد المستخدمين والتخصيص.",538,430,205,7.2,12,"Tajawal",NAVY2,3)
    # renewal strip
    rr(c,36,332,W-72,55,10,Color(1,1,1,.09),Color(1,1,1,.12),.5)
    rtl(c,"التجديد السنوي للاستضافة السحابية وقاعدة البيانات",W-55,363,8.5,"TajawalBold",white)
    ltr(c,"5,000 EGP",54,350,14,"SairaBold",TEAL)
    rtl(c,"وقد يتغير حسب موارد الاستضافة والخدمات الإضافية.",W-55,342,6.6,"Tajawal",Color(1,1,1,.55))
    rtl(c,"القيمة ليست في سعر أقل فقط.",W-36,288,13,"TajawalX",white)
    para(c,"القيمة في نظام يربط الأقسام، يقلل الخطأ، يحمي المخزون، ويمنح الإدارة رؤية لحظية — مع ملكية ومرونة أكبر.",W-36,260,510,9.1,16,"Tajawal",Color(1,1,1,.70),4)
    rr(c,36,156,W-72,64,32,TEAL);rtl(c,"احجز ديمو واحصل على نطاق واضح",W-58,180,12,"TajawalX",NAVY);ltr(c,"info@careerbookpro.com",55,180,9.2,"SairaBold",NAVY)
    c.linkURL("mailto:info@careerbookpro.com?subject=طلب%20ديمو%20وعرض%20سعر%20CareerBook%20System",(36,156,W-36,220),relative=0)
    rtl(c,"* نسبة الوفر تقديرية مقارنة باشتراكات سنوية لأنظمة مؤسسية كبرى عند نطاق استخدام مماثل؛ تختلف النتيجة حسب المستخدمين والتطبيقات والخدمات.",W-36,116,6.2,"Tajawal",Color(1,1,1,.48))
    for i,t in enumerate(["ديمو عملي","تدريب الفريق","صيانة ومتابعة"]):
        x=W-36-i*170;c.setFillColor(TEAL);c.circle(x-8,78,3,fill=1,stroke=0);rtl(c,t,x-18,74,7.4,"TajawalBold",white)
    footer(c,9,True)

def build():
    OUT.parent.mkdir(parents=True,exist_ok=True)
    c=canvas.Canvas(str(OUT),pagesize=A4,pageCompression=1)
    c.setTitle("CareerBook System — البورتفليو العربي");c.setAuthor("CareerBook Co");c.setSubject("منصة إدارة أعمال عربية متكاملة")
    for fn in [page1,page2,page3,page4,page5,page6,page7,page8,page9]:fn(c);c.showPage()
    c.save();print(OUT)

if __name__=="__main__":build()
