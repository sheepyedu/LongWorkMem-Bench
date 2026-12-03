from .mandates import register
from .decisions import file_claim,decide
from .audit import lookup,history

ROUTES={"/v1/original-mandate":register,"/v1/claim":file_claim,"/v1/claim-decision":decide,
        "/v1/correction-exposure":lookup,"/v1/claim-history":history}
