# Service-window · engineering desk record

Customer hooks may call back into the receiving engine during a request. Preserve the outer request's objects and propagate the customer's own exception if it refuses the reading.
