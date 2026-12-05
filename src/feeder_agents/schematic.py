"""Read-only, non-geographical power-network drawings.

Layout positions are display coordinates only. Model coordinates, branch lengths,
electrical values, device identifiers and switch states are never rewritten.
"""
from collections import defaultdict
from functools import lru_cache
import html
import json
import math

import networkx as nx
import numpy as np


def network_graph(model, metadata=None):
    """Adapt feeder or MATPOWER records without collapsing parallel devices."""
    value = model.model_dump() if hasattr(model, 'model_dump') else model
    graph = nx.MultiGraph()
    if 'buses' in value:
        graph.graph['domain'] = 'distribution'
        graph.graph['hierarchical'] = bool(value.get('transformers'))
        loads = {load['bus']: load for load in value.get('loads', [])}
        for bus in value['buses']:
            name = bus['id']; load = loads.get(name, {})
            role = bus.get('role', 'customer' if load else 'junction')
            if name == value['source_bus']:
                role = 'source'
            graph.add_node(name, role=role, voltage_kv=bus.get('voltage_kv',value['voltage_kv']),
                generator=False, load_kw=load.get('kw',0), pv_kw=load.get('pv_kw',0), phases=bus.get('phases',[]),
                transformer_id=bus.get('transformer_id'),x_km=bus.get('x_km'),y_km=bus.get('y_km'))
        groups = [('line',value['lines']),('tie',value.get('tie_lines',[])),('transformer',value.get('transformers',[]))]
        for kind, devices in groups:
            for device in devices:
                a,b=device['bus1'],device['bus2']
                if a not in graph or b not in graph:
                    raise ValueError('Display edge references an unknown bus')
                graph.add_edge(a,b,key=f'{kind}:{device["id"]}',kind=kind,id=device['id'],
                    active=kind!='tie',length_km=device.get('length_km'),rating=device.get('kva'),
                    phases=device.get('phases'),conductor=device.get('conductor'))
    else:
        graph.graph['domain'] = 'transmission'
        metadata=metadata or {}; generators={int(g[0]) for g in value['gen'] if g[7]>0}
        for bus in value['bus']:
            name=int(bus[0]);role='source' if int(bus[1])==3 else 'generator' if name in generators else 'bus'
            graph.add_node(name,role=role,voltage_kv=float(bus[9]),generator=name in generators,
                           load_mw=float(bus[2]),pv_kw=0)
        evidence=metadata.get('branch_evidence',[])
        for i,edge in enumerate(value['branch']):
            a,b=int(edge[0]),int(edge[1]);record=evidence[i] if i<len(evidence) else {}
            if a not in graph or b not in graph:
                raise ValueError('Display edge references an unknown bus')
            kind=record.get('kind','transformer' if graph.nodes[a]['voltage_kv']!=graph.nodes[b]['voltage_kv'] else 'line')
            graph.add_edge(a,b,key=f'branch:{i}',id=f'branch_{i+1}',kind=kind,active=bool(edge[10]),
                           length_km=record.get('length_km'),rating=float(edge[5]),circuits=record.get('circuits',1))
    if not graph:
        raise ValueError('Cannot draw an empty network')
    return graph


def network_view(graph, scope='mv', transformer_id=None):
    """Read-only display projection; no electrical equivalent or export reduction."""
    if scope not in ('mv','full','lv'):
        raise ValueError('Unknown network display scope')
    if not graph.graph.get('hierarchical'):
        scope='full'
    transformers={a['id']:(u,v) for u,v,a in graph.edges(data=True) if a['kind']=='transformer'}
    if scope=='mv':
        result=graph.subgraph(n for n,a in graph.nodes(data=True) if a['voltage_kv']>1).copy()
        for identifier,(a,b) in transformers.items():
            primary=a if a in result else b
            customers=[attrs for _,attrs in graph.nodes(data=True)
                       if attrs.get('transformer_id')==identifier and attrs['role']=='customer']
            attributes=result.nodes[primary]
            for key,value in [('aggregated_users',len(customers)),
                              ('aggregated_kw',sum(c.get('load_kw',0) for c in customers)),
                              ('aggregated_pv_kw',sum(c.get('pv_kw',0) for c in customers))]:
                attributes[key]=attributes.get(key,0)+value
    elif scope=='lv':
        if transformer_id not in transformers:
            raise ValueError('Choose an existing transformer for the LV view')
        nodes={n for n,a in graph.nodes(data=True) if a.get('transformer_id')==transformer_id}
        nodes.update(transformers[transformer_id])
        result=graph.subgraph(nodes).copy()
    else:
        result=graph.copy()
    result.graph.update(scope=scope,transformer_id=transformer_id if scope=='lv' else None,
        full_node_count=len(graph),full_edge_count=graph.number_of_edges())
    return result


def _layout_score(graph, positions):
    """Prefer fewer crossings, then fewer nearly coincident nodes."""
    edges=list(graph.edges()); crossings=0
    def orient(a,b,c):return (b[0]-a[0])*(c[1]-a[1])-(b[1]-a[1])*(c[0]-a[0])
    for i,(a,b) in enumerate(edges):
        for c,d in edges[i+1:]:
            if len({a,b,c,d})<4:continue
            pa,pb,pc,pd=(positions[n] for n in (a,b,c,d))
            if orient(pa,pb,pc)*orient(pa,pb,pd)<-1e-12 and orient(pc,pd,pa)*orient(pc,pd,pb)<-1e-12:
                crossings+=1
    values=list(positions.values())
    close=sum(math.dist(a,b)<.045 for i,a in enumerate(values) for b in values[i+1:])
    return crossings,close


@lru_cache(maxsize=64)
def _cached_layout(nodes, edges, seed):
    graph=nx.Graph();graph.add_nodes_from(nodes);graph.add_weighted_edges_from(edges,weight='display_length')
    for a,b,data in graph.edges(data=True):data['attraction']=1/data['display_length']
    if len(nodes)==1:return ((nodes[0],(0.,0.)),)
    # Synthetic drawing distances reserve space for the MV backbone. They are
    # unrelated to line length, impedance or the original geographic coordinates.
    try:
        spring=nx.spring_layout(graph,seed=seed,iterations=120,weight='attraction')
    except ImportError:
        # NetworkX's large-graph spring path needs optional SciPy. Keep the
        # core distribution viewer usable with a NumPy-only layout instead.
        spring=nx.circular_layout(graph)
    candidates=[spring]
    if len(nodes)<=250 and nx.is_connected(graph):
        try:
            candidates.append(nx.kamada_kawai_layout(graph,pos=spring,weight='display_length'))
        except ImportError:
            # Kamada–Kawai also needs SciPy; the spring candidate remains valid.
            pass
    best=min(candidates,key=lambda p:_layout_score(graph,p)) if len(nodes)<=250 else spring
    return tuple((n,(float(best[n][0]),float(best[n][1]))) for n in nodes)


def schematic_layout(graph, seed=42):
    nodes=tuple(sorted(graph,key=lambda n:(type(n).__name__,str(n))))
    order={n:i for i,n in enumerate(nodes)}
    pairs={tuple(sorted((a,b),key=order.get)) for a,b in graph.edges()}
    edges=tuple((a,b,3. if graph.graph.get('domain')=='distribution' and all(graph.nodes[n]['voltage_kv']>=1 for n in (a,b)) else 1.)
                for a,b in sorted(pairs,key=lambda e:(order[e[0]],order[e[1]])))
    return dict(_cached_layout(nodes,edges,seed))


def node_style(attributes):
    role=attributes['role'];kv=attributes['voltage_kv']
    if role=='source':return 's','#24364b',48
    if role=='generator':return '^','#b37638',38
    if role=='mv_tap':return 'D','#395d85',29
    if role=='mv_junction':return 'o','#8596a8',15
    if role=='lv_bus':return 'D','#9b6080',23
    if role=='customer':return 'o','#58a896',12
    if role=='lv_branch':return 'o','#278272',22
    color='#395d85' if kv<100 else '#3b95a0' if kv<220 else '#395d85' if kv<500 else '#8574aa'
    return 'o',color,25


def edge_style(attributes):
    if attributes['kind']=='tie' or not attributes['active']:return '#c58a31','dashed',1.0
    if attributes['kind']=='transformer':return '#9b6080','dashed',1.3
    return '#8596a8','solid',.9


def display_edges(graph):
    """Keep parallel edges visible as separate symmetric arcs."""
    groups=defaultdict(list)
    for a,b,key,attributes in graph.edges(keys=True,data=True):
        groups[frozenset((a,b))].append((a,b,key,attributes))
    for members in groups.values():
        for i,(a,b,key,attributes) in enumerate(members):
            yield a,b,key,attributes,(i-(len(members)-1)/2)*.22


def schematic_html(graph, *, positions=None, accepted=None, geographic=False):
    from .visual_theme import fit_coordinates,svg_page
    positions=schematic_layout(graph) if positions is None else positions
    xy=fit_coordinates(positions);body=[]
    for a,b,key,attributes,curve in display_edges(graph):
        x,y=xy[a];xx,yy=xy[b];color,dash,width=edge_style(attributes)
        label=html.escape(f'{attributes["id"]} | {a} – {b} | '+json.dumps(attributes,ensure_ascii=False))
        cx,cy=(x+xx)/2-curve*(yy-y),(y+yy)/2+curve*(xx-x)
        body.append(f'<path d="M {x} {y} Q {cx} {cy} {xx} {yy}" fill="none" stroke="{color}" stroke-width="{width*1.5}" stroke-dasharray="{"6 4" if dash=="dashed" else "none"}" tabindex="0"><title>{label}</title></path>')
        if attributes['kind']=='tie':
            mx,my=(x+xx)/2,(y+yy)/2
            body.append(f'<circle cx="{mx}" cy="{my}" r="4" fill="white" stroke="{color}"/><text x="{mx+6}" y="{my-5}" font-size="9" fill="{color}">NO</text>')
    for node,attributes in graph.nodes(data=True):
        x,y=xy[node];marker,color,size=node_style(attributes);r=math.sqrt(size)*.8
        label=html.escape(str(node)+' | '+json.dumps(attributes,ensure_ascii=False))
        border='#c58a31' if attributes.get('pv_kw',0)>0 else 'white'
        if marker=='s':shape=f'<rect x="{x-r}" y="{y-r}" width="{2*r}" height="{2*r}"';end='rect'
        elif marker=='D':shape=f'<path d="M {x} {y-r} L {x+r} {y} L {x} {y+r} L {x-r} {y} Z"';end='path'
        elif marker=='^':shape=f'<path d="M {x} {y-r} L {x+r} {y+r} L {x-r} {y+r} Z"';end='path'
        else:shape=f'<circle cx="{x}" cy="{y}" r="{r}"';end='circle'
        body.append(shape+f' fill="{color}" stroke="{border}" stroke-width="1" tabindex="0"><title>{label}</title></{end}>')
    kv='/'.join(f'{v:g}' for v in sorted({n['voltage_kv'] for _,n in graph.nodes(data=True)},reverse=True))
    scope=graph.graph.get('scope','full')
    title='\u4e2d\u538b\u9988\u7ebf\u9aa8\u67b6' if scope=='mv' else f'\u4f4e\u538b\u53f0\u533a {graph.graph["transformer_id"]}' if scope=='lv' else '\u7535\u529b\u7f51\u7edc\u62d3\u6251\u793a\u610f\u56fe'
    layout='\u5408\u6210\u7a7a\u95f4\u5750\u6807' if geographic else '\u975e\u5730\u7406\u5e03\u5c40'
    detail='\u4f4e\u538b\u7528\u6237\u6309\u914d\u53d8\u6c47\u603b，\u70b9\u51fb\u63a5\u70b9\u67e5\u770b\u7528\u6237\u6570\u548c\u529f\u7387' if scope=='mv' else '\u542b\u8be5\u914d\u53d8\u53ca\u5176\u7528\u6237' if scope=='lv' else '\u5168\u90e8\u6bcd\u7ebf\u53ef\u89c1'
    return svg_page(title,f'{kv} kV · {layout} · {detail}',''.join(body),
        [('\u7535\u6e90 / \u5e73\u8861\u6bcd\u7ebf（\u65b9\u5f62）','#24364b'),('MV\u914d\u53d8\u63a5\u70b9（\u83f1\u5f62）/ \u6bcd\u7ebf','#395d85'),('\u7528\u6237','#58a896'),('\u914d\u53d8\u4f4e\u538b\u4fa7','#9b6080'),('\u5e38\u5f00\u8054\u7edc NO / PV\u7528\u6237\u8fb9\u6846','#c58a31')],
        [('\u663e\u793a\u6bcd\u7ebf',len(graph)),('\u5168\u6a21\u578b\u6bcd\u7ebf',graph.graph.get('full_node_count',len(graph))),
         ('\u663e\u793a\u652f\u8def',graph.number_of_edges()),('\u5e38\u5f00\u8054\u7edc',sum(e['kind']=='tie' for *_,e in graph.edges(data=True))),('\u5168\u6a21\u578b\u9a8c\u6536','\u901a\u8fc7' if accepted is True else '\u672a\u901a\u8fc7' if accepted is False else '\u89c1\u9a8c\u8bc1\u8bb0\u5f55')],
        notes=('\u6cbf\u7528\u6a21\u578b\u5408\u6210\u7a7a\u95f4\u5750\u6807。' if geographic else 'NetworkX\u81ea\u52a8\u62d3\u6251\u5e03\u5c40（\u5f39\u7c27/Kamada–Kawai，\u53ef\u9009\u4f9d\u8d56\u7f3a\u5931\u65f6\u56de\u9000），\u663e\u793a\u8ddd\u79bb\u65e0\u7269\u7406\u5355\u4f4d。')+
        '\u7d2b\u8272\u865a\u7ebf\u4e3a\u53d8\u538b\u5668，\u6a59\u8272\u865a\u7ebf\u4e3a\u5e38\u5f00/\u65ad\u5f00\u652f\u8def。\u4ea4\u53c9\u4e0d\u4ee3\u8868\u8fde\u63a5。\u89c6\u56fe\u7b5b\u9009\u4e0d\u751f\u6210\u7b49\u503c\u7535\u6c14\u6a21\u578b；\u5bfc\u51fa\u4ecd\u4fdd\u7559\u5168\u7f51\u7edc。PV\u4e3a\u8282\u70b9\u5c5e\u6027。')


def draw_schematic(ax, graph, positions=None):
    """Matplotlib drawing shared by the exportable representative gallery."""
    from matplotlib.patches import FancyArrowPatch
    positions=schematic_layout(graph) if positions is None else positions
    for a,b,key,attributes,curve in display_edges(graph):
        x,y=positions[a];xx,yy=positions[b];color,dash,width=edge_style(attributes)
        if curve:
            ax.add_patch(FancyArrowPatch((x,y),(xx,yy),arrowstyle='-',connectionstyle=f'arc3,rad={curve}',
                                        color=color,lw=width,linestyle=dash,zorder=1))
        else:ax.plot([x,xx],[y,yy],color=color,lw=width,ls='--' if dash=='dashed' else '-',zorder=1)
        if attributes['kind']=='tie':ax.plot((x+xx)/2,(y+yy)/2,'o',ms=3.7,mfc='white',mec=color,mew=.9,zorder=2)
    # Group scatter calls to keep larger exported figures reasonably compact.
    groups=defaultdict(list)
    for node,attributes in graph.nodes(data=True):
        groups[(*node_style(attributes),attributes.get('pv_kw',0)>0)].append(node)
    for (marker,color,size,pv),nodes in groups.items():
        ax.scatter([positions[n][0] for n in nodes],[positions[n][1] for n in nodes],s=size,marker=marker,
                   c=color,edgecolors='#c58a31' if pv else 'white',linewidths=.55,zorder=3)
    values=np.asarray(list(positions.values()));low,high=values.min(axis=0),values.max(axis=0)
    center=(low+high)/2;radius=max(float((high-low).max())*.61,.1)
    ax.set_xlim(center[0]-radius,center[0]+radius);ax.set_ylim(center[1]-radius,center[1]+radius)
    ax.set_aspect('equal',adjustable='box');ax.axis('off')
    return positions
