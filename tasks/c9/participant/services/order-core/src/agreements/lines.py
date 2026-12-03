"""Immutable line entitlements preserve quoted price and the quantity still open to correction."""
from dataclasses import asdict,dataclass,replace
from .keys import component,units


@dataclass(frozen=True)
class Entitlement:
    reference: str
    product: str
    quantity: int
    unit_minor: int
    discount_minor: int
    captured: int = 0
    withdrawn: int = 0
    refunded: int = 0

    def __post_init__(self):
        component(self.reference,"line reference")
        component(self.product,"product code")
        for n in (self.quantity,self.unit_minor,self.discount_minor,self.captured,self.withdrawn,self.refunded):
            units(n)
        if self.quantity==0 or self.discount_minor>self.quantity*self.unit_minor:
            raise ValueError("discount or quantity is incompatible with quoted line")
        if self.captured+self.withdrawn>self.quantity or self.refunded>self.captured:
            raise ValueError("cumulative quantity exceeds the signed entitlement")

    @property
    def gross(self):
        return self.quantity*self.unit_minor-self.discount_minor

    @property
    def open_for_capture(self):
        return self.quantity-self.captured-self.withdrawn

    def cumulative_amount(self, quantity):
        # For partial operations allocate the residual to the final unit of the old line.
        if not 0<=quantity<=self.quantity:raise ValueError("quantity outside line")
        return self.gross*quantity//self.quantity

    def capture(self,n):
        if not 0<n<=self.open_for_capture:raise ValueError("quantity is not open for capture")
        new=replace(self,captured=self.captured+n)
        return new,new.cumulative_amount(new.captured)-self.cumulative_amount(self.captured)

    def refund(self,n):
        if not 0<n<=self.captured-self.refunded:raise ValueError("insufficient settled units")
        new=replace(self,refunded=self.refunded+n)
        return new,-(self.cumulative_amount(new.refunded)-self.cumulative_amount(self.refunded))

    def withdraw(self,n):
        if not 0<n<=self.open_for_capture:raise ValueError("cannot withdraw settled quantity")
        return replace(self,withdrawn=self.withdrawn+n),0

    def record(self):
        return asdict(self)
