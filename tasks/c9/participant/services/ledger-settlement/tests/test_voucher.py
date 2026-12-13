from platform_runtime.testcase import ServiceCase,bind
directory,root=bind(__file__)
from publish import voucher

class RegularVoucher(ServiceCase):
    directory,root,schema=directory,root,"ledger.sql"
    def test_matching_whole_cents(self):
        for r in self.example("whole-cent-vouchers"):
            v=voucher(r["entry"])
            self.assertEqual([v["principal"],v["commission"],v["proceeds"]],r["cash"])
            self.assertEqual(v["receipt_key"],r["entry"]["journal_ref"])

    def test_partial_consent_redirects_flexible_offsets_to_keep_the_restricted_debt_eligible(self):
        from setoff.open_items import Item
        from setoff.election import apportion
        from setoff.treaties import Party, Route
        a,b,x,y=[Party(name,"EU","legacy") for name in ("A","B","X","Y")]
        items=[Item("a",a,1,-100),Item("b",b,1,-100),Item("x",x,1,100),Item("y",y,1,100)]
        routes=[Route(a,x,100,1,"A-X"),Route(a,y,100,3,"A-Y"),Route(b,x,100,1,"B-X")]
        totals,matched,left=apportion(items,routes)
        self.assertEqual(totals["offset_minor"],200)
        self.assertEqual(left,{})
        self.assertEqual({(r["debit"],r["credit"],r["amount"]) for r in matched},{("a","y",100),("b","x",100)})
        self.assertEqual(apportion(list(reversed(items)),list(reversed(routes))),(totals,matched,left))
        limited,_,unpaid=apportion(items,[Route(a,y,75,0,"A-Y"),Route(b,x,90,0,"B-X")])
        self.assertEqual(limited["remaining_cash_legs"],70)
        self.assertEqual(unpaid,{"a":-25,"b":-10,"x":10,"y":25})

    def test_value_position_carries_closed_days_and_reconciles_timing(self):
        from liquidity.daybook import Daybook, Movement, Interval
        def move(ref, booked, valued, amount):
            return Movement.read(dict(entry=ref, booked=booked, value_date=valued, amount=amount))
        book=Daybook(50,[move("original","2025-03-28","2025-03-31",80),
                         move("return","2025-04-01","2025-03-30",-20)])
        period=Interval.read("2025-03-28","2025-03-31")
        statement=book.project(period)
        self.assertEqual(statement["closing"],{"booked":-30,"available":-10})
        self.assertEqual(statement["available_minor_days"],50+50+70-10)
        self.assertEqual(statement["debit_minor_days"],10)
        self.assertEqual(statement["maximum"],{"first_day":"2025-03-30","amount":70})
        bridge=book.cutoff_bridge(period.last)
        self.assertEqual(bridge["awaiting_booking"],{"amount":-20,"entries":["return"]})
        self.assertEqual(bridge["available_less_booked"],20)
        self.assertEqual(book.project(Interval.read("2025-04-01","2025-04-01"))["closing"],{"booked":-10,"available":-10})

    def test_activity_trailers_and_predecessors_are_atomic_across_accounts(self):
        from activityfile.processing import ingest
        from platform_runtime.httpd import Conflict
        rows=[
            "01,Continental,Office,250331,1900,1,,,2/",
            "02,Office,Continental,1,250331,1800,EUR,2/",
            "03,A,EUR,010,100,,,015,95,,/",
            "16,698,5,Z,A-1,,VAL=250401/",
            "49,200,3/",
            "03,B,EUR,010,-30,,,015,-23,,/",
            "16,195,7,Z,B-1,AC-3,VAL=250331/",
            "88,REF=AC-5/",
            "49,-46,4/",
            "98,154,2,9/",
            "99,154,1,11/",
        ]
        cover=[{"account":route,"day":"2025-03-31","statement":route+"/March"} for route in ("A","B")]
        req={"activity":"\r\n".join(rows),"cover":cover}
        for wrong in (req["activity"].replace("49,-46,4","49,-46,3"),
                      req["activity"].replace("99,154","99,153"),
                      req["activity"].replace("02,Office,Continental","02,Office,Elsewhere")):
            with self.subTest(wrong=wrong),self.assertRaises(ValueError):
                ingest(self.store,{**req,"activity":wrong})
        with self.assertRaises(Conflict):
            ingest(self.store,{**req,"previous":{"B/March":"missing/February"}})
        db=self.store.connect()
        for table in ("bank_message","bank_statement","bank_line"):
            self.assertEqual(db.execute("SELECT count(*) FROM "+table).fetchone()[0],0)
        receipt=ingest(self.store,req)
        self.assertEqual(len(receipt["statements"]),2)
        self.assertEqual(ingest(self.store,{**req,"activity":"\n".join(rows)+"\n"}),receipt)
        with self.assertRaises(Conflict):
            ingest(self.store,{**req,"activity":req["activity"].replace("VAL=250401","VAL=250402")})

    def test_status_partial_file_is_atomic_and_keeps_the_original_control_sum(self):
        import json
        from bankxml.status import receive, history
        from bankbook.payments import outbound_file
        from platform_runtime.httpd import Conflict
        rows=[dict(reference=str(i)*64,bank_reference="AC-"+str(i),owner="City",market="EU",due="2025-11-07",
                   currency="EUR",route="West",amount=a,document="Dept1") for i,a in [(1,1234),(2,125),(3,-250)]]
        with self.store.write() as db:
            db.execute("INSERT INTO bank_release VALUES(?,?,?)",("Dept1","2025-11-01",json.dumps({"release_id":"r","instructions":rows})))
            for e in rows:
                db.execute("INSERT INTO bank_payment VALUES(?,?,?,?,?,?,?)",(e["reference"],"Dept1","West","EUR",e["due"],e["amount"],json.dumps(e)))
        file=outbound_file(self.store,{"document":"Dept1","message":"WF1","route":"West"})
        self.assertEqual((file["sum"],file["count"]),(1359,2))
        template="""<Document xmlns="urn:iso:std:iso:20022:tech:xsd:pain.002.001.03"><CstmrPmtStsRpt>
        <GrpHdr><MsgId>Letter-1</MsgId><CreDtTm>2025-11-01T10:00:00-04:00</CreDtTm><InitgPty><Nm>West</Nm></InitgPty></GrpHdr>
        <OrgnlGrpInfAndSts><OrgnlMsgId>WF1</OrgnlMsgId><OrgnlCtrlSum>13.5900</OrgnlCtrlSum><GrpSts>PART</GrpSts></OrgnlGrpInfAndSts>
        <OrgnlPmtInfAndSts><OrgnlPmtInfId>{batch}</OrgnlPmtInfId>{items}</OrgnlPmtInfAndSts></CstmrPmtStsRpt></Document>"""
        line="""<TxInfAndSts><OrgnlEndToEndId>AC-1</OrgnlEndToEndId><TxSts>ACSP</TxSts></TxInfAndSts>"""
        def xml(items):
            return template.format(batch=file["batches"][0]["batch"],items=items)
        with self.assertRaises(Conflict):
            receive(self.store,{"xml":xml(line+line.replace("AC-1","AC-9"))})
        self.assertEqual(history(self.store,{"reference":rows[0]["reference"]})["events"],[])
        receipt=receive(self.store,{"xml":xml(line)})
        self.assertEqual(receive(self.store,{"xml":"\n"+xml(line)}),receipt)
        info=history(self.store,{"reference":rows[0]["reference"]})
        self.assertEqual(info["events"][0]["created"],"2025-11-01T14:00:00.000000+00:00")
        self.assertEqual(info["report"],{"state":"ACSP","source":["Letter-1"]})
        self.assertEqual(history(self.store,{"reference":rows[1]["reference"]})["report"]["state"],"unreported")

        from bankxml.status import original_notice
        original=original_notice(self.store,{"bank":"West","notice":"Letter-1"})
        self.assertEqual(original["xml"],xml(line))
        self.assertEqual(original["receipt"],receipt)
        changed=xml(line).replace("<TxInfAndSts>","<PmtInfSts>PART</PmtInfSts><TxInfAndSts>",1)
        with self.assertRaises(Conflict):
            receive(self.store,{"xml":changed})
        self.assertEqual(original_notice(self.store,{"bank":"West","notice":"Letter-1"}),original)

    def test_decimal_presentation_retains_every_nonzero_source_digit(self):
        from decimal import localcontext
        from settlement.trial import currencies
        def read(value,ccy="EUR",cash=False):
            return currencies(self.store,{"currency":ccy,"amount":value,"cash":cash})
        with localcontext() as ctx:
            ctx.prec=3
            for raw,wanted in [("922337203685477.580700000",2**63-1),
                               ("-922337203685477.5808",-2**63),("1.00000000",10000),
                               ("1.05e-2",105),("-0e+1000000",0)]:
                self.assertEqual(read(raw)["units"],wanted)
            for bad in ("922337203685477.580700000000000000000001",
                        "1.000000000000000000000000000000001","1e2000000","3e-2000000",
                        "922337203685477.5808","-922337203685477.5809"):
                with self.assertRaises(ValueError):read(bad)
            self.assertEqual(read("22.000","JPY",True)["units"],22)
            self.assertEqual(read("0.12500000","KWD",True)["units"],125)
            with self.assertRaises(ValueError):read("22.01","JPY",True)

    def test_final_page_waits_for_the_first_page_and_the_previous_close(self):
        from bankxml.importer import ingest,page_status,finish_pages
        from bankbook.statement import import_statement
        from platform_runtime.httpd import Conflict
        from platform_runtime.store import Store
        from pathlib import Path
        def page(n,message,opening,closing,terminal,mark_open,mark_close):
            def balance(code,value,interim):
                sub="<SubTp><Cd>INTM</Cd></SubTp>" if interim else ""
                return (f"<Bal><Tp><CdOrPrtry><Cd>{code}</Cd></CdOrPrtry>{sub}</Tp>"
                        f'<Amt Ccy="EUR">{value}</Amt><CdtDbtInd>CRDT</CdtDbtInd>'
                        "<Dt><Dt>2025-04-01</Dt></Dt></Bal>")
            return f'''<Document xmlns="urn:iso:std:iso:20022:tech:xsd:camt.053.001.08">
<BkToCstmrStmt><GrpHdr><MsgId>{message}</MsgId></GrpHdr><Stmt><Id>April</Id>
<StmtPgntn><PgNb>{n}</PgNb><LastPgInd>{str(terminal).lower()}</LastPgInd></StmtPgntn>
<Acct><Id><Othr><Id>Wharf</Id></Othr></Id><Ccy>EUR</Ccy></Acct>
{balance("OPBD",opening,mark_open)}{balance("CLBD",closing,mark_close)}
<Ntry><NtryRef>Apr-{n}</NtryRef><Amt Ccy="EUR">1.00</Amt><CdtDbtInd>DBIT</CdtDbtInd>
<Sts><Cd>BOOK</Cd></Sts><BookgDt><Dt>2025-04-01</Dt></BookgDt><ValDt><Dt>2025-04-01</Dt></ValDt>
<BkTxCd><Prtry><Cd>SERVICE_FEE</Cd></Prtry></BkTxCd></Ntry></Stmt></BkToCstmrStmt></Document>'''

        def submit(xml):
            return ingest(self.store,{"xml":xml,"previous":{"April":"March"}})
        last=page(2,"end","4.00","3.00",True,True,False)
        first=page(1,"start","5.00","4.00",False,False,True)
        filed=submit(last)
        self.assertEqual(filed["file"]["missing_through_highest"],[[1,1]])
        self.assertEqual(filed["statements"],[])
        self.assertEqual(submit("\n"+last),filed)
        db=self.store.connect()
        self.assertEqual(db.execute("SELECT count(*) FROM bank_statement").fetchone()[0],0)
        with self.assertRaises(Conflict):
            submit(page(1,"start","6.00","5.00",False,False,True))
        with self.assertRaises(ValueError):
            submit(page(1,"start","5.00","4.00",False,False,False))
        self.assertEqual(submit(first)["file"]["state"],"awaiting predecessor")
        view=page_status(self.store,{"number":"April"})
        self.assertEqual(view,finish_pages(self.store,{"number":"April"}))
        import_statement(self.store,{"number":"March","route":"Wharf","currency":"EUR","from":"2025-03-31",
                                     "through":"2025-03-31","opening":500,"closing":500,"lines":[]})
        # The new worker opens the same durable records, with neither of the XML messages in memory.
        successor=Store(Path(self.store.path),self.root/"infra/migrations/ledger.sql")
        self.addCleanup(successor.connect().close)
        result=finish_pages(successor,{"number":"April"})
        self.assertEqual((result["state"],result["statement"]["closing"],result["statement"]["entries"]),("booked",300,2))
        self.assertEqual(submit(last),filed)
        self.assertEqual(finish_pages(self.store,{"number":"April"}),result)
        with self.assertRaises(Conflict):
            submit(page(3,"extra","3.00","2.00",True,True,False))
