import("stdfaust.lib");
declare name "Spectral Storm Pad";
freq = hslider("freq",440,20,20000,1);
gain = hslider("gain",0.5,0,1,0.001);
gate = button("gate");
mouth = hslider("Formant",0.32,0,1,0.001) : si.smoo;
glint = hslider("Shimmer",0.26,0,1,0.001) : si.smoo;
wind = hslider("Air",0.38,0,1,0.001) : si.smoo;
f = freq*1.008;
gust = (0.64+0.24*os.osc(0.23)+0.12*os.osc(0.71))*no.noise;
hollow(r) = gust : (+ : de.fdelay(2048,min(2046,ma.SR/max(36,f*r)))) ~ *(0.69);
cloud(r) = hollow(r) : fi.resonbp(490+mouth*1400,2.8,1);
envelope = gain*en.adsr(0.68,0.52,0.78,0.72,gate);
ear(r,b) = (0.29*os.osc(f+b)+wind*0.56*cloud(r)
           + glint*(0.12*os.osc(f*2.998+b)+0.052*os.osc(f*5.012-b))
           + 0.07*os.osc(f*1.501)) : fi.highpass(2,168) : *(envelope);
process = ear(0.997,-0.67),ear(1.003,0.67);
