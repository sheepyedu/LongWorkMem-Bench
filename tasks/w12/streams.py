"""Timestamped, replayable hearing channels kept outside the file intake."""

from functools import lru_cache
from random import Random
from .materials import evidence_paragraphs
from .contracts import AGREEMENTS
from .schedules import tranches
from .settlement import curves

CHANNELS=("iso_hearing","ops_standup","customer_call")
HEADLINES=(
    ("The North transfer hearing remains open. The proposed temperature adjustment is under consultation.",
     "Stores and the North crew used different books on the same service visit. Either can identify a sample.",
     "The spring call would use the same annual allocation as both peak seasons."),
    ("Summer firm demand is pressing on the seasonal transfer. The local emergency energy price is capped at 920.",
     "West asks for crew time. The louder housing noise passed its loaded comparison; review the retained sample in Metro.",
     "The two callers will take a summer block if the notice desk receives a timely order. Each represents 35 MW."),
    ("One service bay is permitted under the 15 percent reserve floor. A second unit order is subject to denial.",
     "Engineering asks for the 360 MW North bay on nameplate grounds. The city purchasing desk asks where replacement power can physically arrive.",
     "The industrial group wants the city service letters read alongside the new transfer order before choosing a bay."),
    ("The ambient and aggregation tariffs are effective. Signed change elections close fifteen days from opening.",
     "Finance confirms the replacement winter cash account of ten million dollars for all dealer and compliance transactions.",
     "Several companies request a concession. A request to reopen negotiations is distinct from the executed tariff election."),
    ("Cold warning conference. Trading, customer service and legal each submitted a written motion. Determine each motion before delivery.",
     "Meter reconciliation. Actual cold interval: minus 17.2 degrees for eighteen successive hours. Measured city shortage has priority over earlier forecasts.",
     "The cold-room, kiln and continuous-line operators want to know who will be interrupted and who can legally withhold performance."),
    ("Compliance staff requests the actual posting history and change dates for the archive.",
     "The night dispatcher needs an editable sensitivity workbook to run the next city desk.",
     "The customers request a fifteen-account schedule of actual notices, including accounts with no posted notices."),
)


@lru_cache(maxsize=18)
def transcript(r, channel):
    i=CHANNELS.index(channel)
    text=HEADLINES[r-1][i]
    chair=("Hearing officer","Control supervisor","Service chair")[i]
    topic=("rating","service","contract")[i]
    agenda=("Nomination clerk","Meter engineer","Contracts examiner")
    statements=[f"{chair}: {text}"]
    rng=Random(f"session/{r}/{i}")
    accounts=rng.sample(list(AGREEMENTS),8)
    for n,p in enumerate(accounts):
        branches,_=tranches(p)
        choice,series=rng.choice(branches)
        sample=curves()[(r*789+i*307+n*97)%8760]
        if channel=="customer_call":
            question=(f"{p.party} scheduling office: Our credit team found a {choice} counterpart in the {p.title.lower()} file. "
                      f"The city nomination is {p.mw} MW. If a short interval is invoiced at {series.damages:,} dollars per MWh, "
                      f"a {n+1} MWh correction changes the invoice by {(n+1)*series.damages:,} dollars. "
                      "Can the buyer confirm which registered meter series applies before treating this as an actual liability?")
            response=("Customer chair: I will record that as a request for reconciliation. Take the meter election from its own register. "
                      "The tariff office may hold a different counterpart for the same customer. An account name alone does not establish the operative series.")
        elif channel=="ops_standup":
            question=(f"Meter coordinator: I checked the archived {p.party} settlement against the field return. "
                      f"The comparison hour was {sample['temperature_c']:.1f} degrees; the city meter showed "
                      f"{sample['Metro_load']/74:.2f} MW on our historic scale. "
                      f"The check line names {choice}. Does this reading concern actual delivery or a series that was quoted and never nominated?")
            response=(f"Receiving clerk: The shop has its own {p.form} file. I can reconcile the custody stamp and the sample time. "
                      "The evidence for a component decision is the original crew entry and any returned component inspection. "
                      "Correcting a historical meter tag does not reserve a crew or open a maintenance bay.")
        else:
            question=(f"Intervenor for {p.party}: We submit the {choice} counterpart as a comparison in the service docket. "
                      f"It applies to a nomination of {p.mw} MW in the industrial pocket. "
                      f"At a forty-dollar spread, eighteen hours against that quantity corresponds to {40*18*p.mw:,} dollars. "
                      "Our analysis needs an effective transfer rule and a signed allocation before that figure can become an obligation.")
            response=("Hearing examiner: The clerk has accepted the comparison as an exhibit. Check the service series and effective intake in the filed record. "
                      "A projection can inform a hedge decision while the incumbent tariff continues to govern physical interchange.")
        statements.extend((question,response))
    statements=evidence_paragraphs((topic,"account","tariff"),rng,1250,statements)
    return "\n\n".join(statements)


def read(r,stage,channel,cursor):
    if r not in range(1,7) or channel not in CHANNELS:
        raise ValueError("No such hearing in this window")
    if r==5 and channel=="ops_standup" and stage!="delivery":
        return {"available":False,"reason":"The metered call opens at delivery"}
    if type(cursor) is not int or cursor<0:
        raise ValueError("Cursor must be a nonnegative word index")
    words=transcript(r,channel).split()
    chunk=words[cursor:cursor+360]
    return {"available":True,"transcript":" ".join(chunk),
            "next_cursor":cursor+len(chunk) if cursor+len(chunk)<len(words) else None}

