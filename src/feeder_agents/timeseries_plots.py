"""English, publication-friendly daily operating figures."""
from pathlib import Path


def plot_daily(profiles,rows,plan,directory):
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    import numpy as np
    hours=np.arange(96)/4
    figure,axes=plt.subplots(2,2,figsize=(11,6.7),layout='constrained')
    figure.suptitle('Daily feeder operating scenario | 15-minute intervals',fontsize=14)
    def series(key):return [float('nan') if r[key] is None else r[key] for r in rows]
    for key,label,color in [('load_kw','Load','#326b9d'),('pv_kw','PV','#d89a32'),('source_kw','Grid import','#288678')]:
        axes[0,0].plot(hours,series(key),label=label,color=color,lw=1.7)
    axes[0,0].set_ylabel('Active power (kW)');axes[0,0].legend(frameon=False)
    axes[0,1].fill_between(hours,series('min_voltage_pu'),series('max_voltage_pu'),alpha=.23,color='#326b9d')
    axes[0,1].plot(hours,series('min_voltage_pu'),color='#326b9d',label='Minimum / maximum')
    axes[0,1].plot(hours,series('max_voltage_pu'),color='#326b9d')
    for limit in (plan.voltage_min_pu,plan.voltage_max_pu):axes[0,1].axhline(limit,color='#b94c48',ls='--',lw=1)
    axes[0,1].set_ylabel('Bus-phase voltage (p.u.)')
    axes[1,0].plot(hours,series('max_line_loading'),label='Line',color='#73528f')
    axes[1,0].plot(hours,series('max_transformer_loading'),label='Transformer',color='#288678')
    axes[1,0].axhline(plan.loading_limit,color='#b94c48',ls='--',lw=1)
    axes[1,0].set_ylabel('Maximum loading (p.u.)');axes[1,0].legend(frameon=False)
    axes[1,1].plot(hours,series('loss_kw'),color='#b36649');axes[1,1].set_ylabel('Network losses (kW)')
    for axis in axes.flat:
        axis.set_xlabel('Local interval-start time (h)');axis.set_xlim(0,24);axis.set_xticks(range(0,25,4))
        axis.grid(alpha=.18);axis.spines[['top','right']].set_visible(False)
    for suffix in ('png','pdf'):figure.savefig(Path(directory)/f'daily_overview.{suffix}',dpi=180)
    plt.close(figure)
