"""Render one 'anticipated harvest' PNG per variety that has at least one planting enabled.
Weekly pounds come from the Plan tab: each planting's est_total_yield_lb spread evenly over first_harvest_date..harvest_window_end
(the same method as the Weekly tab). Disabled recommended plantings are drawn lightly, at one bag each.
usage: python3 make_images.py IN.ods IMGDIR"""
import sys,os,re,json
import pandas as pd, numpy as np
import matplotlib; matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.dates as mdates
IN,OUT=sys.argv[1],os.path.abspath(sys.argv[2]); os.makedirs(OUT,exist_ok=True)
SHEET='Plantings' if 'Plantings' in pd.ExcelFile(IN,engine='odf').sheet_names else 'Plan'
raw=pd.read_excel(IN,engine='odf',sheet_name=SHEET,header=None)
h=int(raw.index[raw.iloc[:,0]=='species_variety'][0])
p=pd.read_excel(IN,engine='odf',sheet_name=SHEET,header=h); p=p[p.species_variety.notna()].copy()
p['crop']=p.species_variety.str.split(' — ').str[0]
def slug(s): return re.sub(r'[^a-z0-9]+','_',s.lower()).strip('_')[:60]
GREEN,LIGHT="#2f6b3f","#bcd6c2"
index={}
for crop in sorted(p[p.bags_to_plant>0].crop.unique()):
    g=p[(p.crop==crop)&(p.row_type!='start indoors')&p.first_harvest_date.notna()&p.harvest_window_end.notna()].copy()
    per_bag=(g.plants_per_bag*g.est_yield_lb_per_plant).fillna(0)
    g['on']=g.bags_to_plant>0
    g['lb_on']=np.where(g.on,g.est_total_yield_lb.fillna(0),0.0)
    g['lb_off']=np.where(~g.on,per_bag,0.0)
    fig,ax=plt.subplots(figsize=(7.2,2.2),dpi=200)
    food=(g.get('food_crop','yes')!='no').any() if len(g) else False
    if len(g)==0 or (g.lb_on.sum()+g.lb_off.sum())==0:
        ax.text(.5,.5,"No harvest projected (not a harvest crop, or no yield set)",ha='center',va='center',fontsize=9,color="#55645a"); ax.set_axis_off()
        tot_on=tot_off=0.0
    else:
        start=(g.first_harvest_date.min()-pd.Timedelta(days=14)); start=start-pd.Timedelta(days=start.weekday())
        end=g.harvest_window_end.max()+pd.Timedelta(days=14)
        weeks=pd.date_range(start,end,freq='7D')
        on=np.zeros(len(weeks)); off=np.zeros(len(weeks))
        for _,r in g.iterrows():
            d=(r.harvest_window_end-r.first_harvest_date).days+1
            for i,w in enumerate(weeks):
                ov=(min(r.harvest_window_end,w+pd.Timedelta(days=6))-max(r.first_harvest_date,w)).days+1
                if ov>0:
                    on[i]+=r.lb_on/d*ov; off[i]+=r.lb_off/d*ov
        x=mdates.date2num(weeks.to_pydatetime())
        ax.bar(x,on,width=6.2,align='edge',color=GREEN,label="enabled plantings")
        ax.bar(x,off,width=6.2,align='edge',bottom=on,color=LIGHT,edgecolor="#8fb59a",hatch="///",linewidth=.3,label="recommended but disabled (1 bag each)")
        ax.xaxis_date(); n=len(weeks)
        ax.xaxis.set_major_locator(mdates.MonthLocator(interval=1 if n<30 else (2 if n<60 else 3)))
        ax.xaxis.set_major_formatter(mdates.DateFormatter("%b '%y"))
        ax.set_ylabel("lb per week",fontsize=8); ax.tick_params(labelsize=7)
        ax.spines[['top','right']].set_visible(False); ax.grid(axis='y',color="#e1e7e2",linewidth=.5); ax.set_axisbelow(True)
        ax.legend(fontsize=6.5,frameon=False,loc='upper center',bbox_to_anchor=(0.5,-0.16),ncol=2)
        tot_on=float(on.sum()); tot_off=float(off.sum())
        ax.set_ylim(0,max((on+off).max()*1.25,0.5))
    fig.suptitle(f"Anticipated harvest: {crop}",x=0.01,ha='left',fontsize=9.5,fontweight='bold',color="#1d4d2b")
    ax.text(1,1.02,f"enabled: {tot_on:.1f} lb" + (f"  |  if all enabled: {tot_on+tot_off:.1f} lb" if tot_off>0 else ""),transform=ax.transAxes,ha='right',va='bottom',fontsize=7,color="#44544a") if ax.axison else None
    fig.tight_layout(rect=(0,0,1,.93))
    f=os.path.join(OUT,slug(crop)+".png"); fig.savefig(f); plt.close(fig)
    index[crop]={"file":f,"enabled_lb":round(tot_on,1),"all_lb":round(tot_on+tot_off,1),"bags":float(p[(p.crop==crop)&(p.row_type!='start indoors')].bags_to_plant.sum())}
json.dump(index,open(os.path.join(OUT,"index.json"),"w"),indent=1)
print("images:",len(index))
