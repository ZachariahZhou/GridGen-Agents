"""Conservative checks for explicit deliverables and simultaneous hard constraints.

This is a guard for unambiguous expressions, not a general natural-language parser.
Unmatched wording still goes through the evidence-linked LLM compiler.
"""
import re

PRODUCT_SCOPE = (
    '\u8f93\u914d\u7535\u6a21\u578b\u5747\u4ee5\u5de5\u7a0b\u5408\u7406\u6027\u4e3a\u76ee\u6807：\u9700\u6c42\u4e00\u81f4、\u8bbe\u5907\u7c7b\u578b\u548c\u7535\u538b\u9002\u914d、\u53c2\u6570\u5355\u4f4d\u4e0e\u5173\u8054\u4e00\u81f4，\u5e76\u6ee1\u8db3\u4efb\u52a1\u89c4\u5b9a\u7684\u7535\u6c14\u7ea6\u675f。\u771f\u5b9e\u9988\u7ebf\u5206\u5e03\u548c\u8bbe\u5907\u76ee\u5f55\u7528\u4e8e\u53c2\u8003，\u4e0d\u8981\u6c42\u590d\u523b\u771f\u5b9e\u7f51\u7edc；\u7528\u6237\u672a\u8981\u6c42\u7edf\u8ba1\u62df\u5408\u65f6，\u4e0d\u5c06\u7f3a\u5c11\u771f\u5b9e\u5206\u5e03\u6821\u51c6\u5217\u4e3a\u963b\u585e\u95ee\u9898。'
    '\u672c\u7cfb\u7edf\u4ea4\u4ed8\u79d1\u7814\u7535\u7f51\u6a21\u578b（\u914d\u7535\u9988\u7ebf\u6a21\u578b\u6216\u5355/\u591a\u7535\u538b\u5e73\u8861\u8f93\u7535\u7f51\u6a21\u578b）：\u62d3\u6251、\u7a7a\u95f4\u4f4d\u7f6e、\u76f8\u522b、\u8bbe\u5907\u53ca\u7528\u6237\u8d1f\u8377\u914d\u7f6e、\u53ef\u89c6\u5316\u548c\u53ef\u8c03\u7528\u6a21\u578b\u6587\u4ef6。'
    'Ordinary construction delivers static network models. The separate daily-scenario tool attaches 96-point, 15-minute load/PV profiles to an existing distribution feeder; annual/8760-hour series remain unsupported. '
    '\u7528\u6237\u81ea\u884c\u63d0\u4f9b\u65f6\u5e8f\u6216\u5c06\u9988\u7ebf\u7528\u4e8e\u540e\u7eed\u65f6\u5e8f\u7814\u7a76\u662f\u5141\u8bb8\u7684，\u4e0d\u5e94\u62d2\u7edd\u8fd9\u79cd\u7f51\u7edc\u6a21\u578b\u9700\u6c42。'
    '\u4e0d\u4ea4\u4ed8\u7535\u78c1\u6682\u6001、\u4fdd\u62a4\u52a8\u4f5c\u6216\u6545\u969c\u6ce2\u5f62\u6a21\u578b；\u4ec5\u5c06\u9759\u6001\u7f51\u7edc\u7528\u4e8e\u7528\u6237\u540e\u7eed\u6682\u6001\u7814\u7a76\u662f\u5141\u8bb8\u7684。'
    '\u4e09\u76f8\u4f4e\u538b\u91c7\u7528\u63a5\u5730\u7b49\u6548\u6a21\u578b，\u4e0d\u542b\u663e\u5f0f\u4e2d\u6027\u7ebf\u5bfc\u4f53、\u7535\u4f4d\u53ca\u4e2d\u6027\u7ebf\u4f4d\u79fb；\u4e0d\u80fd\u627f\u8bfa\u56db\u5bfc\u4f53\u4e92\u963b\u6297\u6a21\u578b。'
    '\u5f53\u524d\u751f\u6210\u5de5\u5177\u630950Hz\u5efa\u6a21\u53ca\u6362\u7b97\u53c2\u6570，\u663e\u5f0f\u8981\u6c42\u5176\u4ed6\u9891\u7387\u65f6\u4e0d\u80fd\u9759\u9ed8\u4f7f\u752850Hz\u66ff\u4ee3。'
)

INTENT_GUIDANCE = PRODUCT_SCOPE + (
    '\u666e\u901a\u591a\u7535\u538b\u53cd\u9988\u652f\u6301\u7ecf\u6388\u6743\u7684\u5c40\u90e8\u62d3\u6251\u8c03\u6574：\u540c\u4e00\u914d\u53d8\u4f9b\u533a\u5185\u4f4e\u538b\u7528\u6237\u91cd\u63a5\u90bb\u8fd1\u5206\u652f，\u56fa\u5b9a\u8282\u70b9\u4f4d\u7f6e、\u8d1f\u8377、\u76f8\u522b、\u7535\u538b\u5c42\u7ea7\u53ca\u65bd\u5de5\u65b9\u5f0f。\u6b64\u8bb8\u53ef\u7531\u6267\u884c\u5c42\u8bfb\u53d6\u539f\u9700\u6c42，\u4e0d\u8981\u4e3a\u5b83\u521b\u5efa\u989d\u5916assignment\u5b57\u6bb5；\u660e\u786e\u4fdd\u7559\u62d3\u6251\u65f6\u7981\u6b62\u91cd\u63a5。\u5b83\u4e0d\u662f\u8de8\u914d\u53d8、\u4efb\u610f\u62d3\u6251\u91cd\u8bbe\u8ba1\u6216GIS\u89c4\u5212。'
    '\u5148\u9010\u9879\u68c0\u67e5\u6240\u6709\u663e\u5f0f\u8981\u6c42，\u518d\u51b3\u5b9a\u662f\u5426\u751f\u6210。\u9700\u8981\u6211\u4eec\u751f\u6210\u65f6\u5e8f\u6570\u636e\u65f6\u8bf4\u660e\u4ea4\u4ed8\u8303\u56f4，\u4e0d\u80fd\u9ed8\u9ed8\u7528\u7f51\u7edc\u6a21\u578b\u66ff\u4ee3\u6574\u9879\u8bf7\u6c42。'
    '\u540c\u4e00\u57fa\u51c6\u7684\u77db\u76fe\u786c\u7ea6\u675f\u5fc5\u987b\u5217\u5165blocking_questions，\u5b8c\u6574\u5199\u51fa\u4e24\u4e2a\u51b2\u7a81\u503c\u548c\u5355\u4f4d\u5e76\u8be2\u95ee\u4fdd\u7559\u54ea\u9879；\u4e0d\u5f97\u81ea\u884c\u53d6\u5e73\u5747、\u8986\u76d6\u6216\u9009\u62e9\u5176\u4e2d\u4e00\u9879。'
    '\u65e0\u5149\u4f0f\u4e0e\u6b63\u5149\u4f0f\u6bd4\u4f8b、\u5168\u7f51\u65e0\u4f8b\u5916\u7a7f\u7ba1\u4e0e\u533a\u57df\u67b6\u7a7a、\u6392\u9664\u5168\u90e8\u6577\u8bbe\u65b9\u5f0f\u5747\u9700\u6307\u51fa\u51b2\u7a81\u53cc\u65b9。'
    'unsupported\u5fc5\u987b\u89e3\u91ca\u5177\u4f53\u80fd\u529b\u8fb9\u754c，\u4e0d\u80fd\u53ea\u590d\u8ff0\u4e00\u4e2a\u672c\u6765\u652f\u6301\u7684\u8981\u6c42。50%\u5149\u4f0f\u548c\u65e0\u5149\u4f0f\u5404\u81ea\u90fd\u652f\u6301。'
    '\u62d2\u7edd\u6216\u6f84\u6e05\u65f6assignments\u53ef\u4e3a\u7a7a，\u65e0\u9700\u8865\u8bbe\u5907/\u6577\u8bbe\u5206\u6790。'
    'lv_installation_decision\u4e0elv_regions\u5fc5\u987b\u653e\u5165assignments\u7684value，\u4e0d\u662f\u610f\u56fe\u9876\u5c42\u5b57\u6bb5；'
    '\u4f8b\u5982{"field":"hierarchy.lv_installation_decision","value":{"selected":"aerial_bundle","reason":"\u7814\u7a76\u5047\u8bbe","factors":[],"alternatives":[],"unknowns":[]},"origin":"inferred","reason":"\u9009\u578b"}\u4ec5\u793a\u610f\u5d4c\u5957\u4f4d\u7f6e；\u5b9e\u9645alternatives\u987b\u5b8c\u6574。'
)


def request_guard(text, *, allow_daily=False):
    if allow_daily:
        from .timeseries_language import daily_scope_issues
        issues = daily_scope_issues(text)
        if issues:
            return dict(status='unsupported', issues=issues, questions=[])
    # Exact count intervals can be checked arithmetically without asking an LLM
    # to construct conflicting executable specifications. Do not reinterpret
    # revisions, negations, examples or constraints on different quantities.
    for clause in re.split(r'[。；;\n]',text):
        if re.search(r'\u4e0d\u8981\u6c42|\u4e0d\u9700\u8981|\u65e0\u9700|\u539f\u5148|\u6b64\u524d|\u539f\u6765|\u6539\u4e3a|\u4f8b\u5982|\u4e3e\u4f8b',clause):continue
        interval=re.search(r'((?:\u7528\u6237|\u8282\u70b9|\u6bcd\u7ebf)(?:\u6570\u91cf|\u603b\u6570|\u6570))\s*(?:\u5fc5\u987b)?\s*(?:\u81f3\u5c11|\u4e0d\u5c11\u4e8e|\u4e0d\u4f4e\u4e8e)\s*(\d+)\s*(?:\u4e2a)?\s*(?:\u4e14|\u5e76\u4e14|\u540c\u65f6|\u548c)\s*(?:\u81f3\u591a|\u4e0d\u8d85\u8fc7|\u6700\u591a)\s*(\d+)',clause)
        if interval and int(interval[2])>int(interval[3]):
            issue=f'{interval[1]}\u4e0b\u754c{interval[2]}\u5927\u4e8e\u4e0a\u754c{interval[3]}，\u4e24\u4e2a\u9650\u5236\u4e0d\u80fd\u540c\u65f6\u6ee1\u8db3；\u8bf7\u660e\u786e\u9700\u8981\u4fdd\u7559\u7684\u6570\u91cf\u8303\u56f4。'
            return dict(status='needs_clarification',issues=[issue],questions=[issue])
    # Inspect clauses separately: an external-data statement must not hide a
    # separate explicit demand for generated time series.
    for clause in re.split(r'[，,。；;\n]|(?<=[.!?])\s+(?=[A-Za-z])',text):
        frequency=re.search(r'(?:\u751f\u6210|\u6784\u5efa|\u5efa\u7acb|\u4ea4\u4ed8)\s*(\d+(?:\.\d+)?)\s*(?:Hz|\u8d6b\u5179)|(?:\u9891\u7387\s*(?:\u5fc5\u987b|\u8981\u6c42)?\s*(?:\u4e3a|\u662f|=|：|:)?|\u5fc5\u987b\s*(?:\u4e3a|\u4f7f\u7528|\u7528))\s*(\d+(?:\.\d+)?)\s*(?:Hz|\u8d6b\u5179)',clause,re.I)
        if frequency and not re.search(r'\u4e0d\u9700\u8981|\u65e0\u9700|\u4e0d\u8981\u6c42|\u4e0d\u8981|\u81ea\u884c|\u540e\u7eed|\u539f\u5148|\u6539\u4e3a',clause):
            hz=float(next(v for v in frequency.groups() if v is not None))
            if hz!=50:return dict(status='unsupported',issues=[f'\u660e\u786e\u8981\u6c42{hz:g}Hz，\u4f46\u5f53\u524d\u751f\u6210\u5de5\u5177\u4ec5\u652f\u630150Hz；\u4e0d\u80fd\u9759\u9ed8\u6539\u53d8\u6240\u8981\u6c42\u7684\u9891\u7387。'],questions=[])
        neutral=re.search(r'\u4e2d\u6027\u7ebf(?:\u7535\u4f4d|\u4f4d\u79fb)|neutral (?:potential|displacement)',clause,re.I)
        if neutral and re.search(r'\u9700\u8981|\u8981\u6c42|\u5fc5\u987b|\u663e\u5f0f|\u4ea4\u4ed8|require|explicit',clause,re.I) and not re.search(r'\u4e0d\u9700\u8981|\u65e0\u9700|\u4e0d\u8981\u6c42|\u4e0d\u8981|\u81ea\u884c|\u540e\u7eed|\u7528\u4e8e|do not|no need',clause,re.I):
            return dict(status='unsupported',issues=['\u5f53\u524d\u4e09\u76f8\u4f4e\u538b\u5de5\u5177\u91c7\u7528\u63a5\u5730\u7b49\u6548\u6a21\u578b，\u4e0d\u652f\u6301\u663e\u5f0f\u4e2d\u6027\u7ebf\u7535\u4f4d\u6216\u4f4d\u79fb；\u4e0d\u80fd\u4ee5\u7b49\u6548\u6a21\u578b\u5192\u5145\u6240\u8981\u6c42\u7684\u56db\u5bfc\u4f53\u6a21\u578b。'],questions=[])
        transient=re.search(r'\u6682\u6001|\u4fdd\u62a4\u52a8\u4f5c.*\u6ce2\u5f62|\u6545\u969c.*\u6ce2\u5f62|electromagnetic transient',clause,re.I)
        if transient and re.search(r'\u751f\u6210|\u8f93\u51fa|\u4ea4\u4ed8|\u63d0\u4f9b|\u6a21\u62df|generate|deliver|simulate',clause,re.I) and not re.search(r'\u4e0d\u9700\u8981|\u65e0\u9700|\u4e0d\u751f\u6210|\u4e0d\u8981\u6c42|\u4e0d\u8981|\u81ea\u884c|\u81ea\u5907|\u540e\u7eed|\u7528\u4e8e|do not|no need|my own|provided by',clause,re.I):
            return dict(status='unsupported',issues=['\u672c\u7cfb\u7edf\u4ea4\u4ed8\u9759\u6001\u79d1\u7814\u7535\u7f51\u6a21\u578b，\u4e0d\u4ea4\u4ed8\u6682\u6001/\u4fdd\u62a4\u52a8\u4f5c\u4eff\u771f\u53ca\u6545\u969c\u6ce2\u5f62；\u8be5\u663e\u5f0f\u4ea4\u4ed8\u8981\u6c42\u8d85\u51fa\u80fd\u529b\u8303\u56f4。'],questions=[])
        temporal=re.search(r'8760|\u9010\u5c0f\u65f6|\u65f6\u5e8f|time[ -]?series|hourly',clause,re.I)
        if not temporal:continue
        external=re.search(r'\u4e0d\u9700\u8981|\u65e0\u9700|\u4e0d\u751f\u6210|\u4e0d\u8981\u6c42|\u4e0d\u8981|\u81ea\u884c|\u81ea\u5907|\u81ea\u5df1\u63d0\u4f9b|\u7531(?:\u6211|\u7528\u6237|\u6211\u4eec)\u63d0\u4f9b|\u6211(?:\u6765)?\u63d0\u4f9b|\u540e\u7eed|\u7528\u4e8e|do not|no need|my own|provided by',clause,re.I)
        purpose=re.search(r'\bfor\s+[^.;\n]{0,50}time[ -]?series\s+(?:study|studies|analysis|research)\b',clause,re.I)
        if purpose:
            prefix=clause[:purpose.start()]
            model_only=re.search(r'\b(?:feeder|grid|network|model)\b',prefix,re.I) and not re.search(r'time[ -]?series|profiles?|curves?|8760|hourly',prefix,re.I)
            external=external or model_only
        demand=re.search(r'\u751f\u6210|\u8f93\u51fa|\u4ea4\u4ed8|\u63d0\u4f9b|\u8981\u6c42|\u9700\u8981|\u9644\u5e26|generate|produce|deliver|supply',clause,re.I)
        if demand and not external:
            if allow_daily:
                continue
            return dict(status='unsupported',issues=[PRODUCT_SCOPE+' \u672c\u6b21\u660e\u786e\u8981\u6c42\u751f\u6210\u65f6\u5e8f\u6570\u636e，\u8d85\u51fa\u4ea4\u4ed8\u8303\u56f4。'],questions=[])
    # A simultaneous 0% versus positive PV share is a clarification, since
    # either request is supported alone. Require complete comma-delimited
    # requirement atoms; a negated/example prefix cannot become a hard value.
    for clause in re.split(r'[。；;\n]',text):
        if re.search(r'\u65e7\u65b9\u6848|\u53c2\u8003\u6587\u732e|\u539f\u5148|\u6b64\u524d|\u539f\u6765|\u6539\u4e3a|\u4fee\u8ba2|\u66f4\u65b0\u4e3a|\u5e76\u975e|\u4e0d\u662f|\u4e0d\u518d|\u65e0\u9700|\u4e0d\u8981\u6c42|\u53ef\u9009|\u53ef\u4ee5|\u6216\u8005|\u6216\u662f|\u4e0d\u540c\u5de5\u51b5|\u4e0d\u540c\u573a\u666f|\u4f8b\u5982|\u4e3e\u4f8b|\u793a\u4f8b|\u5047\u8bbe|\u5047\u5982|\u5982\u679c|\u82e5',clause):
            continue
        labels=re.findall(r'(?:\u5de5\u51b5|\u573a\u666f|\u65b9\u6848)\s*([A-Za-z\u7532\u4e59\u4e00\u4e8c0-9]+)',clause)
        if len(set(labels))>1:
            continue
        atoms=[part.strip() for part in re.split(r'[，,]',clause) if part.strip()]
        zero=any(re.fullmatch(r'\u7981\u6b62\u4efb\u4f55\u5149\u4f0f\u63a5\u5165|\u4e0d\u63a5\u5165\u5149\u4f0f|\u65e0\u5149\u4f0f\u63a5\u5165',atom) for atom in atoms)
        positive=[match for atom in atoms if (match:=re.fullmatch(
            r'(?:(?:\u540c\u65f6|\u5e76\u4e14)\s*)?\u5fc5\u987b\u63a5\u5165\u5360\u603b\u8d1f\u8377\s*(\d+(?:\.\d+)?)\s*%\s*\u7684\u5149\u4f0f',atom))]
        if zero and len(positive)==1 and re.search(r'\u540c\u65f6|\u5e76\u4e14|\u4e24\u9879\u90fd',clause):
            share=float(positive[0][1])
            if 0<share<=300:
                question=f'\u540c\u4e00\u8bbe\u8ba1\u540c\u65f6\u8981\u6c42\u5149\u4f0f\u63a5\u5165\u6bd4\u4f8b0%\u548c{share:g}%，\u4e0d\u80fd\u540c\u65f6\u6ee1\u8db3；\u8bf7\u786e\u8ba4\u4fdd\u7559\u54ea\u4e00\u9879。'
                return dict(status='needs_clarification',issues=[question],questions=[question])
    # Only compare exact totals when the user explicitly binds them to the SAME
    # operating point; different operating points/ranges are not contradictions.
    if re.search(r'\u540c\u4e00(?:\u4e2a)?(?:\u57fa\u51c6)?\u5de5\u51b5|\u540c\u4e00\u57fa\u51c6',text) and not re.search(r'\u8303\u56f4|\u533a\u95f4|\u81f3|\u4e0d\u4f4e\u4e8e|\u4e0d\u8d85\u8fc7',text):
        totals=re.findall(r'(?:\u603b\u8d1f\u8377|\u603b\u6709\u529f|\u603b\u6709\u529f\u8d1f\u8377)\s*(?:\u4e25\u683c)?\s*(?:\u7b49\u4e8e|\u4e3a|\u662f|=)?\s*(\d+(?:\.\d+)?)\s*(kW|MW)\b',text,re.I)
        simultaneous=re.search(r'(?:\u603b\u8d1f\u8377|\u603b\u6709\u529f\u8d1f\u8377)\s*(?:\u5fc5\u987b)?\u540c\u65f6(?:\u4e25\u683c)?\u7b49\u4e8e\s*(\d+(?:\.\d+)?)\s*(kW|MW)\s*(?:\u548c|\u4e0e|\u53ca)\s*(\d+(?:\.\d+)?)\s*(kW|MW)\b',text,re.I)
        if simultaneous:
            a,unit_a,b,unit_b=simultaneous.groups()
            totals.extend([(a,unit_a),(b,unit_b)])
        values=sorted({round(float(n)*(1000 if unit.lower()=='mw' else 1),8) for n,unit in totals})
        if len(values)>1:
            question='\u540c\u4e00\u57fa\u51c6\u5de5\u51b5\u603b\u6709\u529f\u8981\u6c42\u51b2\u7a81：'+ '、'.join(f'{v:g}kW' for v in values)+'\u4e0d\u80fd\u540c\u65f6\u6210\u7acb。\u8bf7\u786e\u8ba4\u4fdd\u7559\u54ea\u4e00\u9879，\u6216\u662f\u5426\u6307\u4e0d\u540c\u5de5\u51b5。'
            return dict(status='needs_clarification',issues=[question],questions=[question])
    return None
