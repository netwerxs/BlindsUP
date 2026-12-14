// 50 candidate level-up jingles. Each is one phrase on one instrument, played
// with plain Web Audio, so the pick can be copied straight into index.html.
// Notes: "D4 F#4+A4_2 -" = note or chord, _beats (default 1), "-" is a rest.
const INSTRUMENTS={
  // p: [ratio,amp,decay multiplier]; ring: struck, dies away by itself;
  // otherwise held for the note's length and released over `rel` seconds.
  bell:   {p:[[1,1,1],[2,.45,.7],[2.76,.3,.5],[4.1,.15,.35]],ring:1.8},
  chime:  {p:[[1,1,1],[2.76,.4,.6],[5.4,.12,.3]],ring:2.6},
  marimba:{p:[[1,1,1],[3.99,.25,.3],[9.2,.05,.15]],ring:.7},
  musicbox:{p:[[1,1,1],[3,.2,.5],[6.3,.07,.25]],ring:1.3},
  vibes:  {p:[[1,1,1],[4,.2,.4]],ring:2.2,trem:5.5},
  kalimba:{p:[[1,1,1],[5.4,.18,.2]],ring:1},
  steel:  {p:[[1,1,1],[2,.6,.6],[3.01,.25,.4],[4.2,.1,.3]],ring:.9},
  piano:  {p:[[1,1,1],[2,.35,.6],[3,.18,.45],[4,.08,.3]],wave:'triangle',ring:1.6},
  harp:   {p:[[1,1,1],[2,.25,.5]],wave:'triangle',ring:2},
  glass:  {p:[[1,1,1],[1.003,.8,1],[3.01,.15,.4]],ring:2.4,att:.03},
  brass:  {p:[[1,.6],[1.004,.5]],wave:'sawtooth',att:.04,rel:.15,lp:1800},
  synth:  {p:[[1,.5],[1.008,.5]],wave:'square',att:.01,rel:.12,lp:2000},
  chip:   {p:[[1,.5]],wave:'square',att:.004,rel:.03},
  organ:  {p:[[1,.6],[2,.35],[3,.2],[4,.12]],att:.02,rel:.12},
  flute:  {p:[[1,1],[2,.12]],att:.06,rel:.15,vib:5},
  strings:{p:[[.997,.4],[1,.4],[1.005,.4]],wave:'sawtooth',att:.18,rel:.5,lp:2200},
  pluck:  {p:[[1,.7],[1.006,.6]],wave:'sawtooth',ring:.9,lp:1900},
  guitar: {p:[[1,.5],[1.006,.5]],wave:'sawtooth',att:.01,rel:.15,lp:2200,drive:4},
};
// [instrument, seconds per beat, notes, name]
const JINGLES=[
  ['bell',.16,'D4 F#4 A4 D5 A4 D5 F#5_2 D5+F#5+A5_8','Rising bells'],
  ['bell',.22,'G5 E5 C5 G4 C5+E5+G5_8','Falling bells'],
  ['bell',.3,'C5 E5 D5 G4_2 G4 D5 E5 C5_5','Clock tower'],
  ['chime',.45,'E5 C5 G4_4','Station chime'],
  ['chime',.35,'C5 E5 G5 C6_5','Four tubes'],
  ['chime',.28,'A4 E5 C#5 A5 E5+A5_6','Doorway'],
  ['marimba',.13,'C4 E4 G4 C5 E5 G5 E5 G5 C6_3 C5+E5+G5_4','Marimba run'],
  ['marimba',.15,'G4 G4 - C5 - E5 D5 - G5_2 - C5+E5+G5_4','Bounce'],
  ['marimba',.12,'D5 B4 G4 B4 D5 G5 D5 B5 - G4+B4+D5_4','Skip'],
  ['marimba',.17,'F4 A4 C5 A4 A#4 D5 F5 D5 F5+A5_5','Island'],
  ['musicbox',.19,'E5 G5 C6 B5 G5 A5 F5 D5 E5+G5+C6_6','Music box'],
  ['musicbox',.16,'A5 E5 F5 C5 D5 A4 B4 E5 A4+C#5+E5_6','Wind down'],
  ['musicbox',.24,'D5 A5 F#5 D6 C#6 A5 D5+F#5+A5_6','Lullaby'],
  ['vibes',.2,'C4 E4 G4 B4 D5_2 C4+E4+G4+B4+D5_8','Lounge'],
  ['vibes',.3,'F4+A4+C5 G4+A#4+D5 A4+C5+E5 A#4+D5+F5+A5_7','Velvet'],
  ['vibes',.18,'A5 - E5 - C5 D5 E5 - A4+C5+E5_6','Late night'],
  ['kalimba',.14,'G4 B4 D5 E5 D5 B4 D5 G5_2 - G4+D5+G5_4','Kalimba'],
  ['kalimba',.18,'C5 G4 E5 C5 G5 E5 C6_5','Pebbles'],
  ['steel',.15,'C5 - C5 E5 - G5 F5 E5 D5 - G5 C5+E5+G5_5','Beach'],
  ['steel',.13,'D5 F#5 A5 F#5 G5 B5 A5 - D5+F#5+A5+D6_5','Calypso'],
  ['piano',.15,'C4 G4 C5 E5 G5 C6 - C4+E4+G4+C5_7','Piano sweep'],
  ['piano',.2,'E4+G#4+B4 E4+G#4+B4 - A4+C#5+E5 B4+D#5+F#5 E4+B4+E5+G#5_7','Piano fanfare'],
  ['piano',.11,'B4 C5 D5 E5 F#5 G5 A5 B5 - G4+B4+D5+G5_8','Scale up'],
  ['piano',.25,'A4 C5 E5 D5 C5 B4 A4+C5+E5+A5_6','Minor turn'],
  ['harp',.08,'D3 A3 D4 F#4 A4 D5 F#5 A5 D6_2 D4+F#4+A4+D5_10','Harp up'],
  ['harp',.09,'C6 A5 G5 E5 D5 C5 A4 G4 E4 D4 C4+G4+C5+E5_10','Harp down'],
  ['glass',.4,'C5+G5 D5+A5 E5+B5_2 C5+E5+G5+D6_6','Glass'],
  ['glass',.22,'E5 B5 G#5 E6_2 B5+E6_6','Sparkle'],
  ['brass',.14,'G4 G4 G4 C5_3 G4 C5_2 E5+G5_6','Call to table'],
  ['brass',.18,'C4+E4+G4 C4+E4+G4 D#4+G4+A#4_2 F4+A4+C5_2 G4+C5+E5_6','Big win'],
  ['brass',.13,'F4 A4 C5 F5_2 - C5 F5+A5_6','Charge'],
  ['brass',.24,'D4+A4 F#4+D5 G4+E5 A4+F#5_6','Royal'],
  ['synth',.11,'A4 C#5 E5 A5 G#5 E5 F#5 C#6 A5+C#6_6','Neon'],
  ['synth',.16,'E4+B4 - E4+B4 G4+D5 - A4+E5_2 B4+F#5_5','Stadium'],
  ['synth',.09,'C5 G4 C5 E5 D5 A4 D5 F#5 E5 B4 E5 G#5_6','Climb'],
  ['chip',.08,'C5 E5 G5 C6 G5 C6 E6_2 - C6_5','Arcade'],
  ['chip',.1,'G4 C5 - G4 C5 E5 - G5 F5 G5_6','8-bit start'],
  ['chip',.07,'E5 F5 F#5 G5 - G5 - C6_2 B5 C6_6','Power up'],
  ['organ',.25,'C4+E4+G4 F4+A4+C5 G4+B4+D5 C4+G4+C5+E5_7','Organ cadence'],
  ['organ',.12,'G4 C5 E5 G5_2 E5 G5_3 C5+E5+G5_6','Ballpark'],
  ['flute',.22,'D5 E5 F#5 A5_2 F#5 E5 D5 A5_5','Meadow'],
  ['flute',.17,'G5 E5 A5 G5 C6 A5 B5 D6 C6_6','Songbird'],
  ['strings',.45,'C4+G4+E5 D4+A4+F5 E4+B4+G5 C4+G4+E5+C6_5','Swell'],
  ['strings',.3,'D4 A4 D5 F#5 D4+A4+D5+F#5+A5_9','Sunrise'],
  ['pluck',.14,'E4 G4 A4 B4 D5 B4 E5_2 E4+B4+E5_5','Country pick'],
  ['pluck',.19,'A3+E4 - C4+G4 D4+A4 - E4+B4_2 A4+E5_5','Strum'],
  ['pluck',.11,'D5 A4 F#4 A4 D5 F#5 A5 F#5 D4+A4+D5+F#5_6','Banjo roll'],
  ['guitar',.15,'D4 D5 A4 G4 G5 A4 F#5 A4 D4+A4+D5_8','Rock lick'],
  ['guitar',.2,'E4+B4 E4+B4 - G4+D5 A4+E5_2 - E4+B4+E5_8','Power chords'],
  ['guitar',.13,'A4 C5 D5 D#5 E5 G5 A5_2 G5 A4+E5+A5_8','Blues run'],
];
function jingleHz(n){
  const m=/^([A-G])(#?)(\d)$/.exec(n);
  const semi={C:0,D:2,E:4,F:5,G:7,A:9,B:11}[m[1]]+(m[2]?1:0);
  return 440*Math.pow(2,(semi-9)/12+(+m[3]-4));
}
// Schedules jingle `j` into `out`, starting at ctx time t0; returns its end time.
function playJingle(ctx,j,out,t0){
  const [name,beat,notes]=j,ins=INSTRUMENTS[name];
  let t=t0,end=t0;
  for(const token of notes.split(' ')){
    const [chord,beats]=token.split('_'),len=beat*(+beats||1);
    if(chord!=='-'){
      const tones=chord.split('+');
      for(const tone of tones)for(const [ratio,amp,dm=1] of ins.p){
        const o=ctx.createOscillator(),g=ctx.createGain(),att=ins.att||.006;
        const vol=amp/Math.sqrt(tones.length),f=jingleHz(tone)*ratio;
        const stop=ins.ring?t+ins.ring*dm:t+len+ins.rel;
        o.type=ins.wave||'sine';o.frequency.value=f;
        g.gain.setValueAtTime(.0001,t);
        g.gain.linearRampToValueAtTime(vol,t+att);
        if(!ins.ring)g.gain.setValueAtTime(vol,t+Math.max(att,len*.9));
        g.gain.exponentialRampToValueAtTime(.0001,stop);
        let last=g;
        if(ins.trem||ins.vib){
          const lfo=ctx.createOscillator(),depth=ctx.createGain();
          lfo.frequency.value=ins.trem||ins.vib;lfo.connect(depth);
          if(ins.vib){depth.gain.value=f*.006;depth.connect(o.frequency);}
          else{last=ctx.createGain();last.gain.value=.8;depth.gain.value=.2;depth.connect(last.gain);g.connect(last);}
          lfo.start(t);lfo.stop(stop+.05);
        }
        o.connect(g);last.connect(out);o.start(t);o.stop(stop+.05);
        end=Math.max(end,stop);
      }
    }
    t+=len;
  }
  return end;
}
// The signal chain for one jingle: optional drive and tone filter, reverb, then
// a lowpass and limiter so small speakers don't crackle. Returns its input.
function jingleBus(ctx,j,dest){
  const ins=INSTRUMENTS[j[0]],bus=ctx.createGain(),mix=ctx.createGain();
  let head=bus;
  if(ins.drive){
    const sh=ctx.createWaveShaper(),curve=new Float32Array(256);
    for(let k=0;k<256;k++)curve[k]=Math.tanh(ins.drive*(k/128-1));
    sh.curve=curve;bus.gain.value=.35;head.connect(sh);head=sh;
  }else bus.gain.value=.3;
  if(ins.lp){const f=ctx.createBiquadFilter();f.type='lowpass';f.frequency.value=ins.lp;head.connect(f);head=f;}
  const len=Math.floor(ctx.sampleRate*1.8),ir=ctx.createBuffer(2,len,ctx.sampleRate);
  for(let c=0;c<2;c++){const d=ir.getChannelData(c);for(let k=0;k<len;k++)d[k]=(Math.random()*2-1)*Math.pow(1-k/len,3);}
  const conv=ctx.createConvolver(),wet=ctx.createGain(),lp=ctx.createBiquadFilter(),lim=ctx.createDynamicsCompressor();
  conv.buffer=ir;wet.gain.value=.3;lp.type='lowpass';lp.frequency.value=2800;
  lim.threshold.value=-14;lim.knee.value=10;lim.ratio.value=12;
  head.connect(mix);head.connect(conv);conv.connect(wet);wet.connect(mix);
  mix.connect(lp);lp.connect(lim);lim.connect(dest);
  return bus;
}
