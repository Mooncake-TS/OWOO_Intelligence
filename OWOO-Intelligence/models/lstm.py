"""Small NumPy LSTM, trained by BPTT; no heavyweight cloud dependency."""
import numpy as np

class LSTM:
    def __init__(self, features, hidden=12, seed=42):
        self.hidden=hidden
        rng=np.random.default_rng(seed)
        self.rng=rng
        self.params={'W':rng.normal(0,1/np.sqrt(features+hidden),(features+hidden,4*hidden)),
                     'b':np.zeros(4*hidden),'V':rng.normal(0,.15,(hidden,1)),'a':np.zeros(1)}
        self.params['b'][hidden:2*hidden]=1
    def _forward(self,x):
        p=self.params; n=len(x); h=np.zeros((n,self.hidden)); c=h.copy(); trace=[]
        for t in range(x.shape[1]):
            z=np.concatenate([x[:,t],h],axis=1); raw=z@p['W']+p['b']; i,f,o,g=np.split(raw,4,axis=1)
            i,f,o=[1/(1+np.exp(-np.clip(v,-40,40))) for v in (i,f,o)];g=np.tanh(g)
            old=c;c=f*c+i*g; h=o*np.tanh(c);trace.append((z,old,c,i,f,o,g))
        return (h@p['V']+p['a']).ravel(),h,trace
    def predict(self,x):return self._forward(x)[0]
    def gradients(self,x,y):
        pred,h,trace=self._forward(x);dy=(2*(pred-y)/len(y))[:,None];p=self.params
        grads={k:np.zeros_like(v) for k,v in p.items()};grads['V']=h.T@dy;grads['a']=dy.sum(axis=0)
        dh=dy@p['V'].T;dc=np.zeros_like(h)
        for z,old,c,i,f,o,g in reversed(trace):
            tc=np.tanh(c); dc=dc+dh*o*(1-tc**2)
            dr=np.concatenate([dc*g*i*(1-i),dc*old*f*(1-f),dh*tc*o*(1-o),dc*i*(1-g**2)],axis=1)
            grads['W']+=z.T@dr;grads['b']+=dr.sum(axis=0);dh=(dr@p['W'].T)[:,-self.hidden:];dc=dc*f
        return grads
    def fit(self,x,y,epochs=45,batch=64,lr=.006):
        m={k:np.zeros_like(v) for k,v in self.params.items()};v={k:a.copy() for k,a in m.items()};step=0
        for _ in range(epochs):
            order=self.rng.permutation(len(x))
            for start in range(0,len(x),batch):
                ix=order[start:start+batch];g=self.gradients(x[ix],y[ix]);step+=1
                norm=np.sqrt(sum(np.sum(a*a) for a in g.values()));factor=min(1,5/max(norm,1e-12))
                for k in g:
                    a=g[k]*factor;m[k]=.9*m[k]+.1*a;v[k]=.999*v[k]+.001*a*a
                    self.params[k]-=lr*(m[k]/(1-.9**step))/(np.sqrt(v[k]/(1-.999**step))+1e-8)
        if not all(np.isfinite(v).all() for v in self.params.values()):raise ValueError('LSTM 학습 수치 불안정')
        return self
