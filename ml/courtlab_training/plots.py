"""Local diagnostic figures. Curves are generated only for the requested partition."""
import os
from . import ART, FIGURES

os.environ.setdefault("MPLCONFIGDIR",str(ART/"mpl-cache"))
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

GREEN = "#007553"
INK = "#182827"
plt.rcParams.update({"text.color":INK,"axes.spines.top":False,"axes.spines.right":False,
                     "axes.titleweight":"bold","axes.titlepad":14,"font.size":11})


def save(fig, name):
    FIGURES.mkdir(exist_ok=True,parents=True)
    fig.tight_layout()
    fig.savefig(FIGURES/(name+".png"),dpi=220,facecolor="white",bbox_inches="tight")
    plt.close(fig)


def bars(file,title,names,series,unit=True):
    fig, ax = plt.subplots(figsize=(max(7,len(names)*1.4),4.5))
    width = .76/len(series)
    for i,(label,values) in enumerate(series.items()):
        marks = ax.bar(np.arange(len(names))+(i-(len(series)-1)/2)*width,values,width,
                       color=[GREEN,INK,"#75ba98"][i],label=label)
        ax.bar_label(marks,fmt="%.2f" if unit else "%.0f",fontsize=9,padding=2)
    ax.set_xticks(range(len(names)),names)
    ax.set_ylim(0,1.12 if unit else max(map(max,series.values()))*1.2)
    ax.set_title(title)
    ax.legend(loc="upper center",bbox_to_anchor=(.5,-.11),ncol=3,frameon=False)
    save(fig,file)


def dataset(split):
    parts = ["train","validation","test"]
    bars("splits","Frozen THETIS partitions",parts,dict(Recordings=[split[p]["recordings"] for p in parts],
         Participants=[len(split[p]["participants"]) for p in parts]),False)
    bars("classes","Recordings by participant group",parts,
         {k:[split[p]["expertise"][k] for p in parts] for k in ("beginner","expert")},False)


def comparison(results, ranked):
    primary = [r for r in results if r["view"]=="movement"]
    names = [r["family"] for r in primary]
    bars("cv","Grouped training folds | macro F1",names,
         {"Mean":[r["mean"] for r in primary],"Fold SD":[r["std"] for r in primary]})
    bars("validation","Validation | movement features",names,
         {k:[r["validation"]["recording"][k] for r in primary] for k in ("accuracy","macro_f1","balanced_accuracy")})
    bars("fit","Macro F1 | apparent fit and unseen players",names,
         {"Training":[r["training"]["macro_f1"] for r in primary],
          "Validation":[r["validation"]["recording"]["macro_f1"] for r in primary]})
    fig,ax = plt.subplots(figsize=(8,5))
    top = ranked[:10][::-1]
    ax.barh([r["name"] for r in top],[r["mean"] for r in top],xerr=[r["std"] for r in top],color=GREEN)
    ax.axvline(0,color=INK,lw=.8)
    ax.set(title="Validation permutation importance",xlabel="Decrease in macro F1 (mean and SD)")
    save(fig,"importance")


def performance(part, result, y, scores):
    from sklearn.metrics import roc_curve, precision_recall_curve
    cm = np.array(result["recording"]["confusion"])
    labels = ["Beginner","Expert"]
    for name,values in (("counts",cm),("normalised",cm/cm.sum(1,keepdims=True))):
        fig,ax = plt.subplots(figsize=(5,4))
        ax.imshow(values,cmap="Greens",vmin=0,vmax=1 if name=="normalised" else cm.max())
        for i,j in np.ndindex(2,2):
            val = values[i,j]
            ax.text(j,i,f"{val:.1%}" if name=="normalised" else str(val),ha="center",va="center",
                    color="white" if val>values.max()*.55 else INK)
        ax.set_xticks([0,1],labels)
        ax.set_yticks([0,1],labels)
        ax.set(title=f"{part.title()} | {name}",xlabel="Predicted group",ylabel="Participant label")
        save(fig,part+"_"+name)
    fp,tp,_ = roc_curve(y,scores)
    precision,recall,_ = precision_recall_curve(y,scores)
    for name,x,z,xlabel,ylabel in (("ROC",fp,tp,"False positive rate","True positive rate"),
                                  ("PR",recall,precision,"Recall","Precision")):
        fig,ax = plt.subplots(figsize=(6,5))
        ax.plot(x,z,color=GREEN,lw=2,drawstyle="steps-post" if name=="PR" else "default")
        ax.plot([0,1],[0,1] if name=="ROC" else [y.mean()]*2,"--",color=INK)
        ax.set(title=f"{part.title()} | {name} for expert group",xlabel=xlabel,ylabel=ylabel,xlim=(0,1),ylim=(0,1.02))
        save(fig,part+"_"+name)
    for name,items in (("styles",result["styles"]),("levels",{k:result[k] for k in ("recording","participant")})):
        bars(part+"_"+name,part.title()+" | "+name,list(items),
             {k:[m[k] for m in items.values()] for k in ("accuracy","macro_f1")})
