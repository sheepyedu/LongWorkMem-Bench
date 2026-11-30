import numpy as np
frame=np.arange(32*48,dtype=np.uint16).reshape(32,48)
mask=np.ones((3,3),bool).tolist()
request=dict(orders=[["B",769],["B",770]],corrections=[[],[[7,8,99]]])
shape=(4, 32, 48)
