"""Build model source files and standalone DAX from the approved PostgreSQL views."""
from collections import defaultdict
from pathlib import Path
import json
import uuid

ROOT = Path(__file__).resolve().parent
TABLES = {
    "bi_dataset":"DimDataset", "bi_type":"DimTransactionType", "bi_hour":"DimSimulationHour",
    "bi_transaction_identity":"DimTransaction", "bi_scope":"DimRunScope", "bi_control":"DimControl",
    "bi_risk_category":"DimRiskCategory", "bi_investigation_status":"DimInvestigationStatus",
    "bi_transactions":"FactTransactions", "bi_audit_exceptions":"FactAuditExceptions",
    "bi_risk_scores":"FactRiskScores", "bi_control_execution":"FactControlExecution",
    "bi_investigations":"FactInvestigations", "bi_investigation_events":"FactInvestigationEvents",
    "bi_evaluation":"FactEvaluationMetrics",
}
RELATIONSHIPS = [
    ("DimRunScope.dataset_id","DimDataset.dataset_id"),
    ("FactTransactions.dataset_id","DimDataset.dataset_id"),
    ("FactAuditExceptions.dataset_id","DimDataset.dataset_id"),
    ("FactRiskScores.scope_key","DimRunScope.scope_key"),
    ("FactInvestigations.scope_key","DimRunScope.scope_key"),
    ("FactInvestigationEvents.case_id","FactInvestigations.case_id"),
    ("FactRiskScores.category","DimRiskCategory.category"),
    ("FactRiskScores.investigation_status","DimInvestigationStatus.investigation_status"),
    ("FactInvestigations.investigation_status","DimInvestigationStatus.investigation_status"),
    ("FactAuditExceptions.control_key","DimControl.control_key"),
    ("FactControlExecution.control_key","DimControl.control_key"),
    *[(f"{table}.{field}", f"{dimension}.{field}")
      for table in ("FactTransactions","FactAuditExceptions","FactRiskScores")
      for field,dimension in (("simulation_hour","DimSimulationHour"),("transaction_type","DimTransactionType"),
                              ("transaction_key","DimTransaction"))],
    ("FactInvestigations.transaction_key","DimTransaction.transaction_key"),
]
MONEY={"amount","sender_opening_balance","sender_closing_balance","receiver_opening_balance","receiver_closing_balance",
       "observed_value","expected_value","signed_residual"}
SCALARS={"text":("string","type text"),"integer":("int64","Int64.Type"),"bigint":("int64","Int64.Type"),
         "double precision":("double","type number"),"numeric":("double","type number"),
         "boolean":("boolean","type logical"),"timestamp without time zone":("dateTime","type datetime")}
MEASURES={}
INT="#,0"
AMT="#,0.00"
RATE="0.00%"
DEC="0.00000"


def measure(group, name, expr, fmt=INT):
    MEASURES[name]=(group,expr,fmt)


def build_measures():
    for name,expr,fmt in (
        ("Total Transactions","COUNTROWS(FactTransactions)",INT),
        ("Total Transaction Value","SUM(FactTransactions[amount])",AMT),
        ("Average Transaction Amount","AVERAGE(FactTransactions[amount])",AMT),
        ("Median Transaction Amount","MEDIAN(FactTransactions[amount])",AMT),
        ("Maximum Transaction Amount","MAX(FactTransactions[amount])",AMT),
        ("Unique Senders","DISTINCTCOUNT(FactTransactions[sender_id])",INT),
        ("Unique Receivers","DISTINCTCOUNT(FactTransactions[receiver_id])",INT),
        ("Transaction Count by Type","[Total Transactions]",INT),
        ("Transaction Value by Type","[Total Transaction Value]",AMT),
        ("Hour-over-Hour Transaction Change",
         "VAR Hour = SELECTEDVALUE(DimSimulationHour[simulation_hour])\nVAR Previous = CALCULATE([Total Transactions], REMOVEFILTERS(DimSimulationHour), DimSimulationHour[simulation_hour] = Hour - 1)\nRETURN IF(NOT ISBLANK(Hour) && NOT ISBLANK(Previous), DIVIDE([Total Transactions] - Previous, Previous))",RATE),
        ("Cumulative Transaction Value",
         "VAR Hour = MAX(DimSimulationHour[simulation_hour])\nRETURN CALCULATE([Total Transaction Value], FILTER(ALLSELECTED(DimSimulationHour[simulation_hour]), DimSimulationHour[simulation_hour] <= Hour))",AMT),
    ):
        measure("Financial",name,expr,fmt)
    for side in ("Sender","Receiver"):
        field=side.lower()+"_id"
        measure("Financial",f"Top 10 {side} Value",f'''
VAR Account = SELECTEDVALUE(FactTransactions[{field}])
VAR Ranking = TOPN(10, ADDCOLUMNS(ALLSELECTED(FactTransactions[{field}]), "@Value", [Total Transaction Value]), [@Value], DESC, FactTransactions[{field}], ASC)
RETURN IF(NOT ISBLANK(Account) && CONTAINS(Ranking, FactTransactions[{field}], Account), [Total Transaction Value])
'''.strip(),AMT)
    measure("Scope","Selected Audit","IF(HASONEVALUE(DimDataset[dataset_id]), SELECTEDVALUE(DimRunScope[audit_run_id]))","")
    measure("Scope","Selected Score Run","IF(HASONEVALUE(DimDataset[dataset_id]), SELECTEDVALUE(DimRunScope[scoring_run_id]))","")
    measure("Scope","Scope Status",'''SWITCH(TRUE(), NOT HASONEVALUE(DimDataset[dataset_id]), "Select one dataset", SELECTEDVALUE(DimDataset[detail_available]) = FALSE(), "Calibration detail stays in PostgreSQL", ISBLANK([Selected Audit]), "Select a compatible audit and score pair", ISBLANK([Selected Score Run]), "Audit available · no score run", "Compatible audit and scoring run")''',"")
    for name,expression,fmt in (
        ("Total Audit Exceptions","COUNTROWS(FactAuditExceptions)",INT),
        ("Unique Flagged Transactions","DISTINCTCOUNT(FactAuditExceptions[transaction_key])",INT),
        ("Flagged Transaction Value","SUMX(VALUES(FactAuditExceptions[transaction_key]), CALCULATE(MAX(FactAuditExceptions[amount])))",AMT),
        ("Diagnostic Finding Records","CALCULATE(COUNTROWS(FactAuditExceptions), FactAuditExceptions[classification] = \"diagnostic\")",INT)
    ):
        measure("Audit",name,f"VAR Run = [Selected Audit]\nRETURN IF(NOT ISBLANK(Run), COALESCE(CALCULATE({expression}, TREATAS({{Run}}, FactAuditExceptions[audit_run_id])), 0))",fmt)
    for name,expression in {
        "Eligible Transactions":"SUM(FactControlExecution[eligible])",
        "Evaluated Transactions":"SUM(FactControlExecution[evaluated])",
        "Not Applicable Transactions":"SUM(FactControlExecution[not_applicable])",
        "Control Flagged Transactions":"SUM(FactControlExecution[flagged])",
        "Control Exception Records":"SUM(FactControlExecution[exception_count])",
        "Active Controls":'CALCULATE(COUNTROWS(FactControlExecution), FactControlExecution[execution_status] IN {"applicable", "partial"})',
        "Disabled Controls":'CALCULATE(COUNTROWS(FactControlExecution), FactControlExecution[execution_status] = "disabled")',
        "Control Execution Status":"SELECTEDVALUE(FactControlExecution[execution_status])",
    }.items():
        scoped=f"CALCULATE({expression}, TREATAS({{Run}}, FactControlExecution[audit_run_id]))"
        if name!="Control Execution Status":
            scoped=f"COALESCE({scoped}, 0)"
        measure("Audit",name,f"VAR Run = [Selected Audit]\nRETURN IF(NOT ISBLANK(Run), {scoped})","" if name.endswith("Status") else INT)
    measure("Audit","Control Exception Rate","DIVIDE([Control Flagged Transactions], [Evaluated Transactions])",RATE)
    measure("Investigation","Evidence In Selected Audit",
            "VAR Run = [Selected Audit]\nRETURN IF(NOT ISBLANK(Run) && SELECTEDVALUE(FactAuditExceptions[audit_run_id]) = Run, 1)")
    measure("Investigation","Score Row In Selected Scope",
            "VAR Run = [Selected Score Run]\nRETURN IF(NOT ISBLANK(Run) && COUNTROWS(FactRiskScores) > 0, 1)")
    for name,expression,fmt in (
        ("Scored Transactions","COUNTROWS(FactRiskScores)",INT),
        ("Weighted Review Triggers","CALCULATE(COUNTROWS(FactRiskScores), FactRiskScores[review_trigger] = TRUE())",INT),
        ("High-Priority Transactions",'CALCULATE(COUNTROWS(FactRiskScores), FactRiskScores[category] IN {"high", "critical"})',INT),
        ("Medium-Priority Transactions",'CALCULATE(COUNTROWS(FactRiskScores), FactRiskScores[category] = "medium")',INT),
        ("Diagnostic-Only Transactions","CALCULATE(COUNTROWS(FactRiskScores), FactRiskScores[diagnostic_only] = TRUE())",INT),
        ("No Review Trigger Transactions",'CALCULATE(COUNTROWS(FactRiskScores), FactRiskScores[category] = "no_review_trigger")',INT),
        ("Average Risk Score","AVERAGE(FactRiskScores[final_score])",AMT),
        ("Maximum Risk Score","MAX(FactRiskScores[final_score])",INT),
        ("High-Priority Transaction Value",'CALCULATE(SUM(FactRiskScores[amount]), FactRiskScores[category] IN {"high", "critical"})',AMT),
        ("Multiple-Control Findings","CALCULATE(COUNTROWS(FactRiskScores), FactRiskScores[triggered_count] > 1)",INT),
    ):
        if name not in ("Average Risk Score","Maximum Risk Score"):
            expression=f"COALESCE({expression}, 0)"
        measure("Risk",name,f"IF(NOT ISBLANK([Selected Score Run]), {expression})",fmt)
    measure("Risk","Review Rate","DIVIDE([Weighted Review Triggers], [Scored Transactions])",RATE)
    measure("Risk","High-Priority Review Rate","DIVIDE([High-Priority Transactions], [Scored Transactions])",RATE)
    measure("Investigation","Total Investigations","IF(NOT ISBLANK([Selected Score Run]), COALESCE(COUNTROWS(FactInvestigations), 0))")
    for status in ("New","Under review","Escalated","Resolved"):
        measure("Investigation",status.title()+" Investigations",
                f'CALCULATE([Total Investigations], FactInvestigations[investigation_status] = "{status}")')
    measure("Investigation","Open Investigations","IF(NOT ISBLANK([Total Investigations]), [Total Investigations] - [Resolved Investigations])")
    measure("Investigation","Resolution Rate","DIVIDE([Resolved Investigations], [Total Investigations])",RATE)
    measure("Investigation","Average Resolution Time (Hours)",
            "IF(NOT ISBLANK([Selected Score Run]), AVERAGE(FactInvestigations[resolution_hours]))",AMT)
    for col,name,fmt in (
        ("tp","True Positives",INT),("fp","False Positives",INT),("tn","True Negatives",INT),("fn","False Negatives",INT),
        ("precision","Precision",RATE),("recall","Recall",RATE),("f1","F1 Score",RATE),
        ("specificity","Specificity",RATE),("false_positive_rate","False Positive Rate",RATE),("lift","Lift",'0.00"x"'),
        ("review_rate","Evaluation Review Rate",RATE),("value_coverage","Fraud-Labelled Transaction Value Coverage",RATE),
    ):
        measure("Frozen Evaluation",name,
                f'VAR Strategy = IF(ISFILTERED(DimEvaluationStrategy), SELECTEDVALUE(DimEvaluationStrategy[strategy_key]), "D_score_ge_40")\nRETURN IF(NOT ISBLANK(Strategy), CALCULATE(SELECTEDVALUE(FactEvaluationMetrics[{col}]), FactEvaluationMetrics[family] = "strategy", FactEvaluationMetrics[metric_key] = Strategy))',fmt)
    measure("Frozen Evaluation","Review Workload","IF(NOT ISBLANK([True Positives]), [True Positives] + [False Positives])")
    for col,name in (("average_precision","Average Precision"),("roc_auc","ROC-AUC")):
        measure("Frozen Evaluation",name,f'CALCULATE(SELECTEDVALUE(FactEvaluationMetrics[{col}]), FactEvaluationMetrics[family] = "ranking")',DEC)
    for name, expression in FORMATTING_MEASURES.items():
        measure("Report Formatting", name, expression, "")


RISK_COLORS = {
    "not_evaluated": "#DCE2E8", "no_review_trigger": "#DCE2E8",
    "low": "#BFD5EB", "medium": "#F2CF83", "high": "#F3AE8E", "critical": "#B95D68",
}
STATUS_COLORS = {
    "No case": "#DCE2E8", "New": "#BFD5EB", "Under review": "#F2CF83",
    "Escalated": "#F2B1B1", "Resolved": "#BCE4D1",
}


def color_switch(driver, colors):
    cases = ", ".join(f'"{label}", "{color}"' for label, color in colors.items())
    return f'SWITCH({driver}, {cases}, "#DCE2E8")'


RISK_DRIVER = "SELECTEDVALUE(FactRiskScores[category])"
FORMATTING_MEASURES = {
    "Risk Cell Color": f"IF(NOT ISBLANK({RISK_DRIVER}), {color_switch(RISK_DRIVER, RISK_COLORS)})",
    "Risk Cell Text Color": f'IF(NOT ISBLANK({RISK_DRIVER}), IF({RISK_DRIVER} = "critical", "#150809", "#18364B"))',
    "Risk Chart Color": color_switch(RISK_DRIVER, {
        **RISK_COLORS, "low": "#5485B6", "medium": "#C18A21", "high": "#C75325", "critical": "#852A38",
    }),
    "Case Status Color": (
        "VAR CaseStatus = IF(ISINSCOPE(FactInvestigations[investigation_status]), "
        "SELECTEDVALUE(FactInvestigations[investigation_status]), SELECTEDVALUE(FactRiskScores[investigation_status]))\n"
        f"RETURN IF(NOT ISBLANK(CaseStatus), {color_switch('CaseStatus', STATUS_COLORS)})"
    ),
}


def write(path, content):
    path.parent.mkdir(parents=True,exist_ok=True)
    path.write_text(content,encoding="utf-8")


def js(path, payload):
    write(path,json.dumps(payload,indent=2,ensure_ascii=False)+"\n")


def build_model(output, snapshot=None):
    definition=output/"AuditIQ.SemanticModel"/"definition"
    js(definition.parent/"definition.pbism",{"$schema":"https://developer.microsoft.com/json-schemas/fabric/item/semanticModel/definitionProperties/1.0.0/schema.json","version":"4.0"})
    write(definition/"database.tmdl","database\n\tcompatibilityLevel: 1604\n")
    write(definition/"model.tmdl","model Model\n\tculture: en-US\n\tdefaultPowerBIDataSourceVersion: powerBI_V3\n"
          +"\n".join("ref table "+table for table in (*TABLES.values(),"DimEvaluationStrategy"))+"\n")
    write(definition/"expressions.tmdl",'''expression PgServer = "localhost:5432" meta [IsParameterQuery=true, Type="Text", IsParameterQueryRequired=true]

expression PgDatabase = "audit_iq" meta [IsParameterQuery=true, Type="Text", IsParameterQueryRequired=true]
''')
    columns=defaultdict(list)
    for row in json.loads((ROOT/"model/columns.json").read_text(encoding="utf-8-sig")):
        columns[row["table_name"]].append((row["column_name"],row["data_type"]))
    for view, table in {**TABLES,"strategy":"DimEvaluationStrategy"}.items():
        spec=columns[view] if view!="strategy" else [("strategy_key","text"),("strategy","text")]
        lines=[f"table {table}"]
        transforms=[]
        for col,dtype in spec:
            data_type,m_type=SCALARS[dtype]
            if col in MONEY:
                data_type,m_type="decimal","Currency.Type"
            transforms.append(f'{{"{col}", {m_type}}}')
            lines += ["",f"\tcolumn {col}",f"\t\tdataType: {data_type}",f"\t\tsourceColumn: {col}",
                      "\t\tsummarizeBy: none"]
            if (table,col)==("DimRiskCategory","risk_category"):
                lines.append("\t\tsortByColumn: category_order")
            if (table,col)==("DimInvestigationStatus","investigation_status"):
                lines.append("\t\tsortByColumn: status_order")
        if table=="DimDataset":
            for name,(folder,expr,fmt) in MEASURES.items():
                lines += ["",f"\tmeasure '{name}' =", *["\t\t\t"+line for line in expr.splitlines()]]
                if fmt:
                    lines.append("\t\tformatString: " + fmt)
                lines.append("\t\tdisplayFolder: "+folder)
        if view=="strategy":
            source='''#table(type table [strategy_key=text, strategy=text], {
  {"A_all_findings", "A · All findings"}, {"B_review_only", "B · Review only"},
  {"C_score_ge_25", "C · Score ≥25"}, {"D_score_ge_40", "D · Score ≥40"}
})'''
        else:
            if snapshot:
                local=(snapshot/f"{view}.csv").resolve().as_posix().replace('"','""')
                access=f'    Raw = Csv.Document(File.Contents("{local}"), [Delimiter=",", Encoding=65001, QuoteStyle=QuoteStyle.Csv]),\n    Approved = Table.PromoteHeaders(Raw),'
            else:
                access=(f'    Source = PostgreSQL.Database(PgServer, PgDatabase, [CreateNavigationProperties=false]),\n'
                        f'    Approved = Source{{[Schema="public", Item="{view}"]}}[Data],')
            source="let\n"+access+"\n    Typed = Table.TransformColumnTypes(Approved, {"+", ".join(transforms)+'}, "en-US")\nin\n    Typed'
        if not snapshot:
            write(ROOT/"power_query"/f"{table}.m",source+"\n")
        lines += ["",f"\tpartition {table} = m", "\t\tmode: import","\t\tsource =",
                  *["\t\t\t"+line for line in source.splitlines()]]
        write(definition/"tables"/f"{table}.tmdl","\n".join(lines)+"\n")
    relationships=[]
    for child,parent in RELATIONSHIPS:
        key=uuid.uuid5(uuid.NAMESPACE_URL,child+">"+parent)
        relationships.append(f"relationship {key}\n\tfromColumn: {child}\n\ttoColumn: {parent}\n")
    write(definition/"relationships.tmdl","\n".join(relationships))
    if not snapshot:
        js(ROOT/"model/relationships.json",[{"many":left,"one":right,"filter":"one-to-many"} for left,right in RELATIONSHIPS])
        for group in sorted({values[0] for values in MEASURES.values()}):
            payload=[f"// {name}\n{name} =\n{expr}\n" for name,(folder,expr,_) in MEASURES.items() if folder==group]
            write(ROOT/"dax"/(group.lower().replace(" ","_")+".dax"),"\n".join(payload))
    return columns


build_measures()
