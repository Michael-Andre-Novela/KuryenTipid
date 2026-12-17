"""Render the sampled exact HAFI references (not interpolated thresholds)."""
import argparse
import json
from pathlib import Path
from fractions import Fraction
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--summary",type=Path,required=True)
    p.add_argument("--output",type=Path,required=True)
    a=p.parse_args()
    rows=json.loads(a.summary.read_text())
    plt.rcParams.update({"font.family":"DejaVu Sans","font.size":9,"axes.spines.top":False,"axes.spines.right":False})
    fig,ax=plt.subplots(figsize=(5.7,3.5),layout="constrained")
    ax.axvspan(-.125,-.001,color="#ECECEC",zorder=0)
    ax.text(-.06,68,"Essential\nshortfall",ha="center",va="center",rotation=90,fontsize=8,color="#555555")
    for alpha in [.18,.55,1.1]:
        ax.axvline(alpha,color="#8B8B8B",linestyle=":",linewidth=.9,zorder=0)
    for household,color,marker in [("H01","#0072B2","o"),("H02","#D55E00","s"),("H03","#009E73","^")]:
        data=[r for r in rows if r["profile"]==household and r["exact_hafi"] is not None]
        x=[float(r["factor"]) for r in data]
        y=[100*float(Fraction(r["exact_hafi"])) for r in data]
        ax.plot(x,y,marker=marker,color=color,linestyle="--",linewidth=1.2,markersize=4,label=household)
    ax.set(xlabel="Budget factor (α)",ylabel="Exact HAFI (%)",xlim=(-.125,1.135),ylim=(30,104))
    ax.set_xticks([-.1,0,.18,.4,.55,.7,.85,1.1],["−0.10","0","0.18","0.40","0.55","0.70","0.85","1.10"],rotation=35,ha="right")
    ax.set_yticks([40,60,80,100])
    ax.grid(axis="y",alpha=.2)
    ax.legend(loc="lower right",frameon=False,ncol=1)
    fig.savefig(a.output,dpi=300,bbox_inches="tight",facecolor="white")
if __name__=="__main__":main()
