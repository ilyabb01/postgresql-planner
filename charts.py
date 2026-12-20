"""Графики для трёх серий из курсовой. Зависимость: matplotlib."""
from pathlib import Path
import csv
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
from matplotlib.ticker import FuncFormatter

ROOT = Path(__file__).resolve().parent
folders = [ROOT / ('bench_20261217_'+s) for s in ('132812','132937','133011')]
colors=['#154668','#b95423','#167867']
labels=['Серия 1','Серия 2','Контроль']
plt.rcParams.update({'font.size':10,'axes.spines.top':False, 'axes.spines.right':False,
                     'axes.spines.left':False,'axes.spines.bottom':False,'axes.titlepad':9,
                     'axes.axisbelow':True,'xtick.major.size':0,'ytick.major.size':0,
                     'text.color':'#181c22','ytick.color':'#23272a','xtick.color':'#23272a'})
def read(file):
    with file.open(encoding='utf-8-sig',newline='') as f:
        return list(csv.DictReader(f))

def save(fig,file):
    fig.savefig(ROOT/file,dpi=330,facecolor='white')
    plt.close(fig)

def draw_effects():
    data=[read(d/'effects.csv') for d in folders]
    fig,axes=plt.subplots(1,3,figsize=(7.85,3.32))
    fig.subplots_adjust(left=.058,right=.988,top=.866,bottom=.235,wspace=.31)
    for i,ax in enumerate(axes):
        ax.set_title(['A   work_mem','B   effective_cache_size','C   JIT'][i],fontsize=10.4,fontweight='bold')
        for s in range(3):
            values=[float(row['ABC'[i]]) for row in data[s]]
            ax.barh([q+(s-1)*.233 for q in range(4)],values,height=.213,color=colors[s],label=labels[s])
        ax.set_ylim(3.55,-.55)
        ax.set_yticks(range(4),['Q1','Q2','Q3','Q4'])
        ax.set_xlim(*[(-36,20),(-4,7),(-9,4)][i])
        ax.set_xticks([[-30,-15,0,15],[-3,0,3,6],[-8,-4,0,3]][i])
        ax.tick_params(pad=4,labelsize=9.6)
        ax.grid(axis='x',color='#d9e0e6',lw=.6)
        ax.axvline(0,color='#202a2d',lw=.8)
    fig.legend(*axes[0].get_legend_handles_labels(),loc='lower center',bbox_to_anchor=(.5,.008),ncol=3,frameon=False)
    save(fig,'effects.png')

def draw_interactions():
    fig,axes=plt.subplots(1,3,figsize=(7.85,3.55),sharey=True)
    fig.subplots_adjust(left=.11,right=.987,top=.863,bottom=.24,wspace=.12)
    for i,(folder,ax) in enumerate(zip(folders,axes)):
        times={int(r['config']):float(r['median_ms']) for r in read(folder/'summary.csv') if r['query']=='3'}
        ax.set_title(labels[i],fontsize=10.5,fontweight='bold')
        ax.set_ylim(250,310)
        ax.set_xlim(-.28,1.28)
        ax.set_yticks(range(260,310,10))
        ax.grid(axis='y',color='#d7dfe2',linewidth=.65)
        ax.set_xticks([0,1],['JIT выкл.','JIT вкл.'])
        for j,k in enumerate([1,5]):
            y=[(times[k+t]+times[k+t+2])/2 for t in (0,1)]
            ax.plot([0,1],y,marker=['o','s'][j],color=colors[j],mec='white',markersize=7,linewidth=1.8,label=f'work_mem = {[1,64][j]} МБ')
            for n,v in enumerate(y):
                off=[8,-13][j]
                ax.annotate(f'{v:.1f}'.replace('.',','),(n,v),textcoords='offset points',xytext=(0,off),
                            ha='center',color=colors[j],fontweight='bold',fontsize=9.3)
    axes[0].set_ylabel('Время, мс')
    fig.legend(*axes[0].get_legend_handles_labels(),loc='lower center',bbox_to_anchor=(.5,.025),ncol=2,frameon=False)
    save(fig,'join.png')
if __name__=='__main__':
    draw_effects()
    draw_interactions()
