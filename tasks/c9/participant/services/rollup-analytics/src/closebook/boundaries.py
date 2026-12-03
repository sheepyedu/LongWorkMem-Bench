from dataclasses import dataclass
from datetime import date,timedelta


from .trading_dates import Period, calendar_day, business_key
from .fiscal_intervals import TradingPeriod, StoreYear


@dataclass(frozen=True)
class TradingCalendar:
    reference: str
    month: int
    anchor_day: int
    weekday: int
    rule: str
    quarter: tuple
    extra_period: int

    @classmethod
    def read(cls, data):
        values=(data["anchor_month"],data["anchor_day"],data["end_weekday"],data["long_period"])
        if any(type(v) is not int for v in values):
            raise ValueError("fiscal anchor, weekday and long period must be integral")
        month, day_number, weekday, extra=values
        if not 1<=month<=12 or not 1<=day_number<=28 or not 0<=weekday<=6 or not 1<=extra<=12:
            raise ValueError("fiscal year definition is outside its supported range")
        q=data["quarter_weeks"]
        if not isinstance(q,list) or any(type(n) is not int for n in q) or sorted(q)!=[4,4,5]:
            raise ValueError("a quarter must declare three periods spanning thirteen weeks")
        if data["roll"] not in ("nearest","preceding","following"):
            raise ValueError("unknown bank year-end convention")
        reference=data["reference"]
        if not isinstance(reference,str) or not reference:
            raise ValueError("a trading charter needs a reference")
        return cls(reference,month,day_number,weekday,data["roll"],tuple(q),extra)

    def year_end(self, label):
        target=date(label,self.month,self.anchor_day)
        later=(self.weekday-target.weekday())%7
        earlier=0 if not later else later-7
        if self.rule=="nearest":
            shift=later if later<4 else earlier
        elif self.rule=="preceding":
            shift=earlier
        else:
            shift=later
        return target+timedelta(days=shift)

    def year(self, label):
        if type(label) is not int or not 2<=label<=9998:
            raise ValueError("unsupported trading year")
        first=self.year_end(label-1)+timedelta(days=1)
        end=self.year_end(label)
        days=(end-first).days+1
        if days not in (364,371):
            raise ValueError("the charter produces neither a 52- nor a 53-week year")
        start=first
        periods=[]
        for i in range(12):
            weeks=self.quarter[i%3]+int(days==371 and i+1==self.extra_period)
            last=start+timedelta(weeks=weeks,days=-1)
            periods.append(TradingPeriod(label,i+1,start,last))
            start=last+timedelta(days=1)
        if periods[-1].through!=end:
            raise ValueError("fiscal periods do not reconcile with the charter")
        return StoreYear(label,first,end,tuple(periods))

    def locate(self, day):
        if not 5<=day.year<=9995:
            raise ValueError("trading date outside reportable years")
        # For anchors near January or December, a fiscal label may fall in
        # another civil year. Compare actual closing dates, not year numbers.
        for label in range(day.year-1, day.year+3):
            year=self.year(label)
            if year.start<=day<=year.through:
                return year,year.on(day)
        raise ValueError("no trading year contains the supplied day")

    def comparisons(self, day):
        year,period=self.locate(day)
        previous=self.year(year.label-1)
        elapsed=(day-period.start).days+1
        last_period=year.periods[period.number-2] if period.number>1 else previous.periods[-1]
        comparable=previous.periods[period.number-1]
        # Compare by trading period, with the prior period's own length.
        # A sixth week may have no counterpart in the comparable year.
        earlier_end=comparable.elapsed_window(elapsed)[1]
        return period, {
            "period_to_date":(period.start,day),
            "previous_period_at_same_day":last_period.elapsed_window(elapsed),
            "previous_year_at_same_day":(comparable.start,earlier_end),
            "year_to_date":(year.start,day),
            "comparable_year_to_date":(previous.start,earlier_end),
        }
