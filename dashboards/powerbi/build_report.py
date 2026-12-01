"""Build the editable PBIP, report layout, theme and model."""
import argparse
import json
from hashlib import sha1
from pathlib import Path

from build_model import ROOT, MEASURES, build_model, js

BASE = "https://developer.microsoft.com/json-schemas/fabric/"
REPORT = "item/report/definition/"
PALETTE = ["#16836B","#5485B6","#18364B","#D6A34B","#C45A5A","#748698"]
THEME = {"name":"Audit IQ","dataColors":PALETTE,"background":"#F5F7FA","foreground":"#18364B",
         "tableAccent":"#16836B","good":"#16836B","neutral":"#D6A34B","bad":"#C45A5A"}
WIDTH, HEIGHT = 1600, 900
DSET="DimDataset.dataset"
RUN="DimRunScope.run_selection"
TYPE="DimTransactionType.transaction_type"
HOUR="DimSimulationHour.simulation_hour"
KEY="DimTransaction.transaction_key"
RISK="DimRiskCategory.risk_category"
STRATEGY="DimEvaluationStrategy.strategy"
RULE="DimControl.rule_id"


def schema(family, version):
    return BASE+family+"/"+version+"/schema.json"


def ident(*parts):
    return sha1("|".join(parts).encode("utf-8")).hexdigest()[:20]


def field(token, alias=None):
    measure = token.startswith("@")
    table,name=("DimDataset",token[1:]) if measure else token.split(".",1)
    source={"SourceRef":{"Source":alias}} if alias else {"SourceRef":{"Entity":table}}
    return {"Measure" if measure else "Column":{"Expression":source,"Property":name}}


def projection(token):
    table,name=("DimDataset",token[1:]) if token.startswith("@") else token.split(".",1)
    return {"field":field(token),"queryRef":f"{table}.{name}","nativeQueryRef":name}


def literal(value):
    return {"expr":{"Literal":{"Value":value}}}


def measure_fill(name):
    return {"solid": {"color": {"expr": field("@"+name)}}}


def apply_investigation_formatting(definition):
    """Update only the targeted visuals, preserving their existing queries and layout."""
    wildcard = {"dataViewWildcard": {"matchingOption": 1}}
    for key, fields in {
        "queue": {
            "FactRiskScores.final_score": "Risk Cell Color",
            RISK: "Risk Cell Color",
            "FactRiskScores.investigation_status": "Case Status Color",
        },
        "balances": {"FactRiskScores.final_score": "Risk Cell Color"},
        "history": {"FactInvestigations.investigation_status": "Case Status Color"},
    }.items():
        path = definition/"pages"/ident("page", "investigation")/"visuals"/ident("investigation", key)/"visual.json"
        payload = json.loads(path.read_text(encoding="utf-8-sig"))
        entries = payload["visual"].setdefault("objects", {}).setdefault("values", [])
        for token, measure_name in fields.items():
            selector = {"data": [wildcard], "metadata": token}
            entry = next((item for item in entries if item.get("selector") == selector), None)
            if entry is None:
                entry = {"selector": selector, "properties": {}}
                entries.append(entry)
            entry["properties"]["backColor"] = measure_fill(measure_name)
            if measure_name == "Risk Cell Color":
                entry["properties"]["fontColor"] = measure_fill("Risk Cell Text Color")
        js(path, payload)
    path = definition/"pages"/ident("page", "risk")/"visuals"/ident("risk", "category")/"visual.json"
    payload = json.loads(path.read_text(encoding="utf-8-sig"))
    payload["visual"].setdefault("objects", {})["dataPoint"] = [
        {"selector": {"data": [wildcard]}, "properties": {"fill": measure_fill("Risk Chart Color")}}
    ]
    js(path, payload)


def condition_filter(token, value, compare=False):
    table=next(iter(field(token).values()))["Expression"]["SourceRef"]["Entity"]
    expr=field(token,"s")
    form={"Comparison":{
        "ComparisonKind":0,"Left":expr,
        "Right":{"Literal":{"Value":value}}}} if compare else {
        "In":{"Expressions":[expr],"Values":[[{"Literal":{"Value":value}}]]}}
    return {"Version":2,"From":[{"Name":"s","Entity":table,"Type":0}],"Where":[{"Condition":form}]}


class Canvas:
    def __init__(self, root, code, title, subtitle):
        self.code = code
        self.name = ident("page",code)
        self.path = root/"pages"/self.name
        self.visuals = {}
        self.text("title", title, 24, 12, 1552, 46, 31)
        self.text("subtitle", subtitle, 24, 58, 1552, 32, 14)

    def add(self, key, x,y,w,h, kind, title=None, roles=None, settings=None, filters=None):
        assert x+w<=WIDTH and y+h<=HEIGHT
        vid=ident(self.code,key)
        attrs={"visualType":kind}
        if roles:
            attrs["query"]={"queryState":{role:{"projections":[projection(token) for token in tokens]}
                                          for role,tokens in roles.items()}}
        if settings:
            attrs.update(settings)
        if title:
            attrs.setdefault("visualContainerObjects",{})["title"]=[{"properties":{
                "show":literal("true"),"text":literal("'"+title.replace("'","''")+"'"),
                "fontSize":literal("12D")}}]
        data={"$schema":schema(REPORT+"visualContainer","2.0.0"),"name":vid,
              "position":{"x":x,"y":y,"width":w,"height":h,"z":len(self.visuals)*1000,
                          "tabOrder":len(self.visuals)*1000},
              "visual":attrs}
        if filters:
            data["filterConfig"]={"filters":filters}
        self.visuals[key]=vid
        js(self.path/"visuals"/vid/"visual.json",data)

    def text(self,key,content,x,y,w,h,size):
        paragraphs=[{"textRuns":[{"value":content,"textStyle":{"fontFamily":"Segoe UI","color":"#18364B",
                    "fontSize":f"{size}px","fontWeight":"bold" if size>=20 else "normal"}}],
                     "horizontalTextAlignment":"left"}]
        self.add(key,x,y,w,h,"textbox",settings={"objects":{"general":[{"properties":{"paragraphs":paragraphs}}]}})

    def slicer(self,key,token,x,y,w=248,h=66,title=None):
        settings={"objects":{"data":[{"properties":{"mode":literal("'Dropdown'")}}]}}
        if key in {"dataset","run","strategy"}:
            settings["objects"]["selection"]=[{"properties":{"singleSelect":literal("true")}}]
        if key in {"dataset","run"}:
            settings["syncGroup"]={"groupName":f"audit_{key}","fieldChanges":True,"filterChanges":True}
        if key=="dataset":
            settings["objects"]["general"]=[{"properties":{"filter":{"filter":condition_filter(token,"'Holdout'")}}}]
        self.add(key,x,y,w,h,"slicer",title,{"Values":[token]},settings)

    def cards(self,names,y):
        width=1552//len(names)
        for i,name in enumerate(names):
            self.add(f"card{i}",24+width*i,y,width-8,86,"card",roles={"Values":["@"+name]})

    def graph(self,key,kind,title,xywh,axis,values,legend=None):
        roles={"Category":[axis],"Y":values}
        if legend:
            roles["Series"]=[legend]
        self.add(key,*xywh,kind,title,roles)

    def table(self,key,title,xywh,values,guard=None,matrix=None):
        filters=None
        if guard:
            filters=[{"name":ident(self.code,key,"guard"),"field":field("@"+guard),"type":"Advanced",
                      "filter":condition_filter("@"+guard,"1L",compare=True)}]
        roles={"Values":values} if matrix is None else {"Rows":[matrix],"Values":values}
        self.add(key,*xywh,"tableEx" if matrix is None else "pivotTable",title,roles,filters=filters)

    def end(self,title,drill=False):
        payload={"$schema":schema(REPORT+"page","1.0.0"),"name":self.name,"displayName":title,
                 "displayOption":"FitToPage","height":HEIGHT,"width":WIDTH,
                 "objects":{"background":[{"properties":{"color":{"solid":{"color":literal("'#F5F7FA'")}},
                                                            "transparency":literal("0D")}}]}}
        if drill:
            name=ident(self.code,"drill")
            payload["filterConfig"]={"filters":[{"name":name,"field":field(KEY),"type":"Categorical","howCreated":"Drillthrough"}]}
            payload["pageBinding"]={"name":"Pod","type":"Drillthrough","parameters":[
                {"name":"Param_"+name,"boundFilter":name,"fieldExpr":field(KEY)}]}
        js(self.path/"page.json",payload)
        return self.name


def common(page):
    for i,(key,field_name,title) in enumerate((("dataset",DSET,"Dataset"),("run",RUN,"Audit / scoring run"),
        ("type",TYPE,"Transaction type"),("hour",HOUR,"Simulation hour"))):
        page.slicer(key,field_name,24+i*264,92,w=252,title=title)
    page.add("scope",1080,92,496,66,"card",roles={"Values":["@Scope Status"]})


def build_report(output):
    js(output/"AuditIQ.pbip",{"$schema":schema("pbip/pbipProperties","1.0.0"),"version":"1.0",
       "artifacts":[{"report":{"path":"AuditIQ.Report"}}],"settings":{"enableAutoRecovery":True}})
    report=output/"AuditIQ.Report"
    # June 2025 Desktop recognizes the 1.x contract for this local byPath binding.
    js(report/"definition.pbir",{"$schema":schema("item/report/definitionProperties","1.0.0"),
        "version":"4.0","datasetReference":{"byPath":{"path":"../AuditIQ.SemanticModel"}}})
    definition=report/"definition"
    js(definition/"version.json",{"$schema":schema(REPORT+"versionMetadata","1.0.0"),"version":"2.0.0"})
    theme_name="AuditIQ-18f0c97d.json"
    js(report/"StaticResources"/"RegisteredResources"/theme_name,THEME)
    js(ROOT/"theme"/"AuditIQ.json",THEME)
    js(definition/"report.json",{"$schema":schema(REPORT+"report","2.0.0"),
       "themeCollection":{"customTheme":{"name":theme_name,"type":"RegisteredResources",
       "reportVersionAtImport":"5.52"}},
       "resourcePackages":[{"name":"RegisteredResources","type":"RegisteredResources",
           "items":[{"name":theme_name,"path":theme_name,"type":"CustomTheme"}]}]})
    first="Executive Financial Overview"
    a=Canvas(definition,"executive","Audit IQ  /  "+first,
             "Recorded transaction value is gross activity. PaySim currency is unspecified. Choose a dataset and a compatible run.")
    common(a)
    a.cards(["Total Transactions","Total Transaction Value","Average Transaction Amount","Unique Senders","Unique Receivers",
             "Weighted Review Triggers","Review Rate"],168)
    for key,kind,title,x,y,axis,vals in [
        ("hour-count","lineChart","Volume by simulation hour",24,262,HOUR,["@Total Transactions"]),
        ("hour-value","lineChart","Value by simulation hour",416,262,HOUR,["@Total Transaction Value"]),
        ("type-count","donutChart","Transaction mix by count",808,262,TYPE,["@Transaction Count by Type"]),
        ("type-value","barChart","Transaction value by type",1200,262,TYPE,["@Transaction Value by Type"]),
        ("sender","barChart","Top 10 senders by value",24,536,"FactTransactions.sender_id",["@Top 10 Sender Value"]),
        ("receiver","barChart","Top 10 receivers by value",416,536,"FactTransactions.receiver_id",["@Top 10 Receiver Value"]),
    ]:
        a.graph(key,kind,title,(x,y,378,262 if y==262 else 336),axis,vals)
    a.table("type-matrix","Transaction type summary",(808,536,768,170),
            ["@Total Transactions","@Total Transaction Value","@Average Transaction Amount","@Review Rate"],matrix=TYPE)
    a.table("drill-source","Transaction drill-through",(808,716,768,156),
            [KEY,"FactTransactions.source_row_id","FactTransactions.sender_id","FactTransactions.receiver_id","FactTransactions.amount"])
    second="Risk and Internal Control Monitoring"
    b=Canvas(definition,"risk","Audit IQ  /  "+second,
             "Diagnostic findings remain separate from review triggers. Evaluation compares frozen predictions with simulator labels.")
    common(b)
    b.cards(["Total Audit Exceptions","Unique Flagged Transactions","Weighted Review Triggers","High-Priority Transactions",
             "Diagnostic-Only Transactions","Review Rate"],168)
    for i,(key,kind,title,axis,values,legend) in enumerate([
        ("category","columnChart","Risk category",RISK,["@Scored Transactions"],None),
        ("score","columnChart","Score distribution","FactRiskScores.final_score",["@Scored Transactions"],None),
        ("controls","barChart","Flagged by control",RULE,["@Control Flagged Transactions"],None),
        ("rates","barChart","Control exception rates",RULE,["@Control Exception Rate"],None),
        ("type-risk","columnChart","Risk by type",TYPE,["@Scored Transactions"],RISK),
        ("hour-risk","lineChart","Risk by simulation hour",HOUR,["@Scored Transactions"],RISK),
        ("overlap","columnChart","Transactions by number of findings rules","FactRiskScores.triggered_count",["@Scored Transactions"],None),
        ("balance","barChart","Diagnostic legs by transaction type",TYPE,["@Diagnostic Finding Records"],"FactAuditExceptions.balance_leg"),
    ]):
        b.graph(key,kind,title,(24+i%4*390,260+i//4*177,378,169),axis,values,legend)
    b.table("performance","Control execution · whole selected audit",(24,617,790,146),[
        RULE,"DimControl.rule_name","@Control Execution Status","@Eligible Transactions","@Evaluated Transactions",
        "@Control Flagged Transactions","@Not Applicable Transactions","@Control Exception Records","@Control Exception Rate"])
    b.slicer("strategy",STRATEGY,824,617,226,61,"Holdout strategy")
    b.table("eval","Holdout metrics · frozen cohort",(1058,617,518,89),
            ["@Precision","@Recall","@F1 Score","@Lift","@Evaluation Review Rate","@Fraud-Labelled Transaction Value Coverage"])
    b.table("strategy-comparison","All frozen strategies",(824,713,752,161),[STRATEGY,"@Precision","@Recall","@F1 Score",
            "@Lift","@Review Workload","@Evaluation Review Rate","@Fraud-Labelled Transaction Value Coverage"])
    b.table("risk-drill","Transaction drill-through",(24,770,384,104),[KEY,"@Maximum Risk Score"],
            guard="Score Row In Selected Scope")
    b.graph("workload","barChart","Review rate and simulator-positive coverage",(416,770,398,104),STRATEGY,
            ["@Evaluation Review Rate","@Fraud-Labelled Transaction Value Coverage"])
    third="Transaction Investigation"
    c=Canvas(definition,"investigation","Audit IQ  /  "+third,
             "Right-click a transaction to drill through, or choose a transaction here. Record case updates in Streamlit.")
    common(c)
    for i,(key,token,title) in enumerate([
        ("risk",RISK,"Risk category"),("score","FactRiskScores.final_score","Risk score"),
        ("rule","FactRiskScores.triggered_controls","Triggered control set"),
        ("status","DimInvestigationStatus.investigation_status","Case status"),
        ("transaction",KEY,"Transaction key"),("account","FactRiskScores.sender_id","Sender account"),
    ]):
        c.slicer(key,token,24+i*260,163,w=250,title=title)
    c.table("queue","Transaction investigation queue",(24,238,1552,195),[
        KEY,"FactRiskScores.source_row_id","FactRiskScores.simulation_hour","FactRiskScores.transaction_type",
        "FactRiskScores.sender_id","FactRiskScores.receiver_id","FactRiskScores.amount","FactRiskScores.final_score",
        RISK,"FactRiskScores.triggered_controls","FactRiskScores.investigation_status"],guard="Score Row In Selected Scope")
    c.table("balances","Recorded balances and score evidence",(24,442,1552,146),[
        KEY,"FactRiskScores.sender_opening_balance","FactRiskScores.sender_closing_balance",
        "FactRiskScores.receiver_opening_balance","FactRiskScores.receiver_closing_balance","FactRiskScores.raw_score",
        "FactRiskScores.final_score","FactRiskScores.contributions","FactRiskScores.amount_cap_adjustment",
        "FactRiskScores.overall_cap_adjustment","FactRiskScores.risk_explanation"],guard="Score Row In Selected Scope")
    c.table("evidence","Triggered findings · observed, expected and threshold",(24,597,1552,158),[
        KEY,"FactAuditExceptions.audit_run_id","FactAuditExceptions.rule_id","FactAuditExceptions.finding_key",
        "FactAuditExceptions.classification","FactAuditExceptions.observed_value","FactAuditExceptions.expected_value",
        "FactAuditExceptions.threshold","FactAuditExceptions.signed_residual","FactAuditExceptions.explanation",
        "FactAuditExceptions.structured_evidence"],guard="Evidence In Selected Audit")
    c.table("history","Investigation status and event history",(24,762,1552,112),[
        "FactInvestigations.case_id","FactInvestigations.investigation_status","FactInvestigations.priority",
        "FactInvestigationEvents.event_type","FactInvestigationEvents.event_utc","FactInvestigationEvents.note"])
    order=[a.end(first),b.end(second),c.end(third,drill=True)]
    js(definition/"pages"/"pages.json",{"$schema":schema(REPORT+"pagesMetadata","1.0.0"),
       "pageOrder":order,"activePageName":order[0]})
    apply_investigation_formatting(definition)
    return len(a.visuals)+len(b.visuals)+len(c.visuals)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output",type=Path,default=ROOT/"report")
    parser.add_argument("--snapshot-dir",type=Path)
    args=parser.parse_args()
    build_model(args.output,args.snapshot_dir)
    visuals=build_report(args.output)
    print(f"3 pages, {visuals} visuals, {len(MEASURES)} DAX measures")


if __name__=="__main__":
    main()
