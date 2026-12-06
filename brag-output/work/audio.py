import numpy as np, wave
SR=44100; B=0.625; DUR=20.0
N=int(SR*DUR); L=np.zeros(N); R=np.zeros(N)
def mid(m): return 440*2**((m-69)/12)
def add(sig,t0,pan=0.0,g=1.0):
    i=int(t0*SR); 
    if i>=N: return
    s=sig[:N-i]*g
    L[i:i+len(s)]+=s*(1-max(0,pan)); R[i:i+len(s)]+=s*(1+min(0,pan))
def env(n,a,r,curve=3):
    t=np.arange(n)/SR; e=np.minimum(1,t/a)*np.exp(-t*curve/ max(r,1e-3)); return e
def tone(f,d,a=.005,dec=None,harm=((1,1),(2,.3),(3,.1))):
    n=int(SR*d); t=np.arange(n)/SR
    s=sum(w*np.sin(2*np.pi*f*h*t) for h,w in harm)
    return s*env(n,a,dec or d)
def pad(freqs,d):
    n=int(SR*d); t=np.arange(n)/SR; s=0
    for f in freqs:
        for det in (-.003,0,.003): s=s+np.sin(2*np.pi*f*(1+det)*t)+.25*np.sin(2*np.pi*2*f*(1+det)*t)
    e=np.minimum(1,t/.9)*np.minimum(1,(d-t)/.9)
    return s*e/ (len(freqs)*3)
chords=[(57,[57,60,64]),(53,[53,57,60]),(48,[48,52,55]),(55,[55,59,62])]  # Am F C G
for ci,(root,notes) in enumerate(chords):
    t0=ci*8*B
    add(pad([mid(n+12) for n in notes],8*B+.5),t0,0,.13)
    for k in range(4):   # bass on beats 1,3,5,7
        add(tone(mid(root-12),1.1*B,.01,.9*B,harm=((1,1),(2,.4))),t0+k*2*B,0,.30)
    # arp on 8ths, from beat 4 of the piece
    arp=[notes[0]+12,notes[1]+12,notes[2]+12,notes[1]+24,notes[2]+12,notes[1]+12,notes[0]+24,notes[1]+12]
    for k in range(16):
        tb=t0+k*B/2
        if tb<2*B: continue
        add(tone(mid(arp[k%8]),.5,.004,.22,harm=((1,1),(2,.2))),tb,(-.35 if k%2 else .35),.10)
# drums from beat 5 (scene 2)
def kick():
    n=int(SR*.3);t=np.arange(n)/SR; f=45+80*np.exp(-t*30)
    return np.sin(2*np.pi*np.cumsum(f)/SR)*np.exp(-t*12)
def hat():
    n=int(SR*.06); x=np.random.RandomState(1).randn(n); x=np.diff(x,prepend=0); return x*np.exp(-np.arange(n)/SR*90)
for b in range(5,32):
    add(kick(),b*B,0,.32 if b<31 else .2)
    add(hat(),b*B+B/2,.3,.05)
# soft ticks / bells (A minor pentatonic) — all on the same clock
def tick(f=1760,g=.05): return tone(f,.06,.001,.02,harm=((1,1),))
def bell(m,g): return tone(mid(m),1.2,.003,.5,harm=((1,1),(2.7,.3),(4,.1)))
S2=5*B
for k in range(int((2.6-1.0)*12)): add(tick(1400+30*(k%3)),1.0+k/12,.1,.05)      # S1 typing
add(bell(81,1),2.7,0,.10)                                                       # send
for t in (.9,2.9,3.7,4.3): add(bell({.9:76,2.9:79,3.7:81,4.3:88}[t],1),S2+t,.2,.12)  # step done
for t in (1.1,1.5,1.9,2.3): add(tick(2200,1),S2+t,-.3,.08)                       # source chips
S3=13*B
for i in range(9): add(tick(1800,1),S3+.55+i*.32,.2,.05)                         # report lines
S4=19*B
for k in range(int((1.45-.5)*26)): add(tick(1500+40*(k%3)),S4+.5+k/26,.1,.045)
for t in (1.55,3.15): add(bell(81,1),S4+t,.2,.09)
for t in (2.2,3.55): add(bell(76,1),S4+t,-.2,.08)
add(bell(79,1),S4+4.3,0,.12)                                                     # download
add(bell(69,1),27*B,0,.14); add(bell(76,1),27*B+.02,0,.10); add(bell(81,1),27*B+.04,0,.08)  # outro
# swell on each scene change (soft noise riser into the beat)
rs=np.random.RandomState(7)
for b in (5,13,19,27):
    n=int(SR*.5); x=np.convolve(rs.randn(n),np.ones(40)/40,'same')*np.linspace(0,1,n)**2
    add(x,b*B-.5,0,.05)
# master
m=np.stack([L,R],1)
f=np.ones(N); f[-int(SR*1.0):]=np.linspace(1,0,int(SR*1.0)); m*=f[:,None]
m=np.tanh(m*1.1); m/=np.abs(m).max(); m*=.7
w=wave.open('music.wav','wb'); w.setnchannels(2); w.setsampwidth(2); w.setframerate(SR)
w.writeframes((m*32767).astype('<i2').tobytes()); w.close()
