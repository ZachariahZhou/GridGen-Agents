"""Publication-friendly comparisons with explicit reference and final curves."""
import numpy as np


def plot_research_scenario(base,selected,before,after,trace,contract,directory):
    try:
        import matplotlib
        matplotlib.use('Agg')
        import matplotlib.pyplot as plt
    except ImportError:return
    hours=np.arange(96)/4
    with plt.rc_context({'font.family':'DejaVu Sans','font.size':10,'axes.spines.top':False,
                          'axes.spines.right':False,'pdf.fonttype':42}):
        fig,axes=plt.subplots(2,3,figsize=(13,7),constrained_layout=True)
        for profile,color,label,style in [(base,'#8b98a5','Reference','--'),(selected,'#1764a0','Designed','-')]:
            load=np.sum([c['p_load_kw'] for c in profile['channels']],axis=0)
            pv=np.sum([c['p_pv_kw'] for c in profile['channels']],axis=0)
            axes[0,0].plot(hours,load,color=color,ls=style,label=label+' load')
            axes[0,0].plot(hours,pv,color='#ca7c1a' if label=='Designed' else '#dfc39c',ls=style,label=label+' PV')
        for evaluation,color,label,style in [(before,'#8b98a5','Reference','--'),(after,'#1764a0','Designed','-')]:
            rows=evaluation['rows']
            axes[0,1].plot(hours,[r['source_kw'] for r in rows],color=color,ls=style,label=label)
            axes[0,2].plot(hours,[r['min_voltage_pu'] for r in rows],color=color,ls=style,label=label+' min')
            axes[0,2].plot(hours,[r['max_voltage_pu'] for r in rows],color=color,ls=style,alpha=.5)
            axes[1,0].plot(hours,[max(r['max_line_loading'] or 0,r['max_transformer_loading'] or 0) for r in rows],color=color,ls=style,label=label)
        axes[0,1].axhline(0,color='black',lw=.7)
        axes[1,0].axhline(contract.baseline.loading_limit,color='#b53434',lw=.8,ls=':')
        evaluated=[r for r in trace if 'index' in r]
        axes[1,1].plot([r['index']+1 for r in evaluated],[min(r['score'],100) for r in evaluated],'.-',color='#1764a0',label='Candidate')
        axes[1,1].plot([r['index']+1 for r in evaluated],np.minimum.accumulate([min(r['score'],100) for r in evaluated]),color='#bc7331',label='Best retained')
        axes[1,1].set(xlabel='Evaluated 96-point candidates',ylabel='Normalized target / limit gap')
        # Metric values come from the caller's AC rows only for the overview; full per-goal values are in goals.csv.
        axes[1,2].axis('off')
        text=['Research contract']+[g.id+': '+g.metric+'\n  '+str(g.lower)+' to '+str(g.upper) for g in contract.goals]
        text+=['Network and equipment fixed',f'Preserve daily load energy: {contract.preserve_load_energy}']
        axes[1,2].text(0,1,'\n'.join(text),va='top',fontsize=9)
        for ax,title,ylabel in [(axes[0,0],'Load and PV','Power (kW)'),(axes[0,1],'Feeder import / export','Source power (kW)'),
                (axes[0,2],'Voltage envelope','Voltage (p.u.)'),(axes[1,0],'Maximum equipment loading','Loading (p.u.)')]:
            ax.set(title=title,xlabel='Local hour',ylabel=ylabel,xlim=(0,24));ax.grid(alpha=.2);ax.legend(fontsize=8)
        axes[1,1].set_title('Search and feedback');axes[1,1].grid(alpha=.2);axes[1,1].legend(fontsize=8)
        fig.savefig(directory/'research_scenario.png',dpi=180);fig.savefig(directory/'research_scenario.pdf');plt.close(fig)
