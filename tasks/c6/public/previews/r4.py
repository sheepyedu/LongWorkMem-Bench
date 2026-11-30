import numpy as np
frame=np.arange(32*48,dtype=np.uint16).reshape(32,48)
mask=np.ones((3,3),bool).tolist()
request=dict(mask=mask,origin=(0,0),mode="reflect",ranks=[2,4,6])
shape=(3, 32, 48)
