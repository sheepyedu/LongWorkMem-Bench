from .grants import grant
from .pinning import bind_order,lookup
from .registrations import register,by_owner


ROUTES={"/v1/register-party":register,"/v1/owner-register":by_owner,"/v1/alias-grant":grant,
        "/v1/pin-identity":bind_order,"/v1/resolve-identity":lookup}
