"""Generate the system-level workflow as a vector PDF.
Run with Python 3 and reportlab installed.
"""
from pathlib import Path
from reportlab.pdfgen import canvas
from reportlab.lib import colors
from math import atan2, sin, cos, pi

OUT = Path(__file__).with_name("system_workflow.pdf")
W, H = 243.5, 273
c = canvas.Canvas(str(OUT), pagesize=(W, H))
c.setTitle("KuryenTipid system workflow")
INK = colors.HexColor("#18262e")
LINE = colors.HexColor("#415a68")
PALE = colors.HexColor("#f1f5f7")
BLUE = colors.HexColor("#dfeaf0")
FAIL = colors.HexColor("#f7efec")
FAIL_LINE = colors.HexColor("#825c50")
GREEN = colors.HexColor("#e6efea")
def y(v): return H-v
def path(pts, stroke=LINE, width=.7, dashed=False, arrow=False):
    c.setStrokeColor(stroke); c.setLineWidth(width); c.setDash(2,2) if dashed else c.setDash()
    p=c.beginPath(); p.moveTo(pts[0][0],y(pts[0][1]))
    for a,b in pts[1:]: p.lineTo(a,y(b))
    c.drawPath(p); c.setDash()
    if arrow:
        x1,y1=pts[-2]; x2,y2=pts[-1]; a=atan2(y2-y1,x2-x1); size=3.2
        p=c.beginPath(); p.moveTo(x2,y(y2))
        for ang in [a+pi*.82,a-pi*.82]:
            p.lineTo(x2+size*cos(ang),y(y2+size*sin(ang)))
        p.close(); c.setFillColor(stroke); c.drawPath(p,stroke=0,fill=1)
def text(x,top,txt,fs=7.7,bold=False,col=INK,align="center"):
    c.setFillColor(col); c.setFont("Helvetica-Bold" if bold else "Helvetica",fs)
    f=c.drawCentredString if align=="center" else c.drawString
    f(x,y(top+fs),txt)
def box(x,top,w,h,heading,small=(),fill=PALE,stroke=LINE,heading_size=8.0):
    c.setFillColor(fill); c.setStrokeColor(stroke); c.setLineWidth(.65)
    c.roundRect(x,y(top+h),w,h,3,stroke=1,fill=1)
    lines=1+len(small); total=heading_size+(len(small)*8.7)
    start=top+(h-total)/2-.8
    text(x+w/2,start,heading,heading_size,True)
    for j,t in enumerate(small): text(x+w/2,start+heading_size+1+j*8.7,t,7.25)
def diamond(x,top,w,h,heading,small):
    c.setFillColor(BLUE); c.setStrokeColor(LINE); c.setLineWidth(.65)
    p=c.beginPath(); p.moveTo(x+w/2,y(top))
    for px,py in [(x+w,top+h/2),(x+w/2,top+h),(x,top+h/2)]: p.lineTo(px,y(py))
    p.close(); c.drawPath(p,stroke=1,fill=1)
    text(x+w/2,top+5.4,heading,7.55,True)
    text(x+w/2,top+14.1,small,7.35)
def word(x,top,t):
    text(x,top,t,6.7,False,LINE,align="left")
# The central planning path is deliberately distinct from the diagnostics.
X, BW, C = 19, 139, 88.5
box(X,2,BW,32,"Household inputs",("Activities, approved appliances, caps;","budget, accrued cost, rate, days"))
box(X,40,BW,18,"Validate and normalize")
box(X,64,BW,18,"Min-cost flow: essentials")
diamond(X,88,BW,28,"Full essential","flow?")
diamond(X,123,BW,28,"Essential cost","within budget?")
box(X,158,BW,34,"Genetic algorithm",("Decode and repair durations;","rank HAFI, then energy"),fill=BLUE)
box(X,198,BW,32,"Verify and return plan",("Activity and appliance hours;","HAFI, energy, projected cost"),fill=GREEN)
box(X,237,BW,27,"At a planning update",("Record expense, rate, days",),fill=PALE)
box(178,88.9,64,25.6,"Physical",("infeasibility",),fill=FAIL,stroke=FAIL_LINE,heading_size=7.7)
box(178,124.2,64,25.6,"Financial",("shortfall",),fill=FAIL,stroke=FAIL_LINE,heading_size=7.7)
for a,b in [(34,40),(58,64),(82,88),(116,123),(151,158),(192,198)]:
    path([(C,a),(C,b)],arrow=True)
path([(C,230),(C,237)],dashed=True,arrow=True)
word(C+4,115.5,"Yes"); word(C+4,150.5,"Yes")
# Keep 'No' labels above branches away from decision and outcome boxes.
path([(158,102),(178,102)],stroke=FAIL_LINE,arrow=True); word(161,93.4,"No")
path([(158,137),(178,137)],stroke=FAIL_LINE,arrow=True); word(161,128.4,"No")
# Optional recovery loop. It returns to the validation step using new inputs.
path([(X,250.5),(5,250.5),(5,49),(X,49)],dashed=True,arrow=True)
c.saveState(); c.translate(13.0,y(180)); c.rotate(90)
c.setFillColor(LINE); c.setFont("Helvetica",6.9); c.drawString(0,0,"Replan with updated state"); c.restoreState()
c.showPage(); c.save()
