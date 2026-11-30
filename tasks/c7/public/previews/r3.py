import numpy as np
frame=np.arange(32*48,dtype=np.uint16).reshape(32,48)
mask=np.ones((3,3),bool).tolist()
request=dict(mask=mask,origin=(0,0),mode="reflect",ranks=[4],roi=[3,4,12,23],tile=[5,8])
shape=(1, 12, 23)
