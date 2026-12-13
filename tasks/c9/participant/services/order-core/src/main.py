from pathlib import Path
from platform_runtime.httpd import run
from casebook import extracts,timeline
from bookings import step,pump
from receiving_office import visit,attended_pump
from agreements.desk import ROUTES
from identity.service import ROUTES as IDENTITIES
from regions.registry import eligibility,correspondent_opinion
from regions.plant_extract import ROUTES as PLANT
from reservations import reserve,notice

if __name__=="__main__":
    support={"/v1/portfolio-close":extracts.portfolio_close, "/v1/portfolio-lines":extracts.portfolio_lines,
             "/v1/booking-credit-file":timeline.credit_file,"/v1/attended-pump":attended_pump,"/v1/office-visit":visit,"/v1/correspondent-mandate":correspondent_opinion,"/v1/booking-status":timeline.status,"/v1/booking-events":timeline.page,
             "/v1/issue-booking-extract":extracts.issue,"/v1/revisit-booking-extract":extracts.compare}
    run({**PLANT,**support,**ROUTES,**IDENTITIES,"/v1/regional-authority":eligibility,"/v1/reserve":reserve,"/v1/notice":notice,"/v1/event":step,"/v1/pump":pump},Path(__file__).resolve().parents[3]/"infra/migrations/booking.sql")
