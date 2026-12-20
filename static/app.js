const $ = (selector) => document.querySelector(selector);
let state = {page:'input', mode:'maksud', kerat:4, request:'', draft:'', original:'', generation:null};
try {const saved=JSON.parse(localStorage.getItem('bina-pantun-gemini-v1')); if(saved && typeof saved.request==='string') state={...state,...saved,page:saved.page==='complete' ? 'complete' : 'input',mode:saved.mode==='tema'?'tema':'maksud'};} catch {}
const schemes = {2:'a-a', 4:'a-b-a-b', 6:'a-b-c-a-b-c', 8:'a-b-c-d-a-b-c-d'};
if (![2,4,6,8].includes(state.kerat)) state.kerat = 4;
function draftForm() { return state.generation?.kerat ?? 4; }
let busy=false;
function save(){try{localStorage.setItem('bina-pantun-gemini-v1',JSON.stringify(state));}catch{}}
function updateMode(){
  $('#request-label').textContent=state.mode==='tema'?'Apakah tema pantun anda?':'Apakah maksud yang ingin disampaikan?';
  $('#request').placeholder=state.mode==='tema'?'Contoh: Persahabatan':'Contoh: Budi yang baik akan sentiasa dikenang.';
  document.querySelectorAll('[name="mode"]').forEach(el=>el.checked=el.value===state.mode);
}
function count(){ $('#char-count').textContent=`${$('#request').value.length}/400`; }
function setPage(page, focus = true) {
  if (page !== 'input' && !state.draft.trim()) {
    if (state.page === 'edit') {
      $('#copy-status').textContent = 'Masukkan pantun atau pilih Tetapkan Semula untuk memulihkan draf.';
      $('#poem-editor').focus();
      return;
    }
    page = 'input';
  }
  if (page === 'input' && state.page !== 'input') featureNextPantun();
  if (state.page === 'complete' && page !== 'complete') releaseCard();
  clearRefinement();
  state.page = page;
  for (const name of ['input', 'results', 'edit', 'complete']) {
    $('#' + name + '-page').hidden = name !== page;
  }
  const step = page === 'edit' ? 'results' : page;
  const sequence = ['input', 'results', 'complete'];
  document.querySelectorAll('[data-step]').forEach(item => {
    const current = item.dataset.step === step;
    item.classList.toggle('current', current);
    item.classList.toggle('done', sequence.indexOf(item.dataset.step) < sequence.indexOf(step));
    if (current) item.setAttribute('aria-current', 'step');
    else item.removeAttribute('aria-current');
  });
  if (page === 'results') renderResults();
  if (page === 'edit') {
    $('#editor-form-label').textContent = 'Pantun ' + draftForm() + ' kerat';
    $('#poem-editor').value = state.draft;
    $('#original-request').textContent = state.request;
    updateLineCount();
    $('#copy-status').textContent = '';
  }
  if (page === 'complete') refreshCard();
  if (focus) {
    $('#' + page + '-title').focus({preventScroll:true});
    window.scrollTo({top:0, behavior:'instant'});
  }
  save();
}
function renderResults(){
  const lines=state.draft.split('\n');
  const kerat = draftForm();
  $('#structure-label').textContent = 'Struktur ' + kerat + ' baris';
  for(const [target,values] of [['#pembayang',lines.slice(0,kerat/2)],['#maksud',lines.slice(kerat/2)]]){$(target).replaceChildren(...values.map(line=>{const p=document.createElement('p');p.textContent=line;return p;}));}
  $('#summary-label').textContent=state.mode==='tema'?'Tema':'Maksud';
  $('#request-summary').textContent=state.request;
  $('#results-title').replaceChildren(document.createTextNode('Pantun untuk '));const em=document.createElement('em');em.textContent=state.mode==='tema'?'tema anda.':'maksud anda.';$('#results-title').append(em);
  $('#generation-error').textContent='';
  const result=state.generation;
  $('#model-used').textContent=result?.opening_from_reference ? `Pembayang rujukan · Maksud oleh ${result.model}` : result?`Dijana oleh ${result.model}`:'Draf tersimpan';
  $('#draft-note').textContent=result?result.retrieval_note:'Semak bahasa dan makna sebelum digunakan.';
  const refinement = result?.refinement;
  const polished = refinement && state.draft === refinement.poem;
  if (polished) $('#model-used').textContent += ' · Diperhalus oleh ' + refinement.editor_model;
  const edited = state.draft !== state.original && !polished;
  const rhyme = edited ? 'semak semula selepas suntingan' : (polished ? refinement.checks : result?.checks)?.rhyme_hint ? 'padanan ejaan dikesan' : 'semak bunyi secara manual';
  $('#automatic-checks').textContent = `Struktur: ${lines.filter(line=>line.trim()).length}/${kerat} baris. Petunjuk rima ${schemes[kerat]}: ${rhyme}.`;
  $('#source-list').replaceChildren(...(result?.references||[]).map(ref=>{const p=document.createElement('p');const source=ref.sources[0];p.textContent=`${source.file} · ${source.sheet||'Rekod'} · ${source.page?'halaman '+source.page:'baris '+source.row}${ref.themes.length?' — '+ref.themes.join(', '):''}`;return p;}));
}
async function refreshStatus(){
  try{
    const response=await fetch('/api/status');
    if(!response.ok)throw new Error();
    const status=await response.json();
    const count=status.dataset.pantun_count;
    $('#corpus-credit').textContent = count ? 'Dipandu oleh ' + count.toLocaleString('en-MY') + ' pantun rujukan' : '';
    $('#system-status').textContent=`${count.toLocaleString()} pantun rujukan · ${status.model}`;
    $('#model-status').textContent = !count ? 'Dataset pantun belum tersedia.' :
      status.model_status.ready || status.model_status.can_load ? '' : status.model_status.message;
    $('#dataset-status').replaceChildren(...status.dataset.files.map(file=>{const p=document.createElement('p');p.textContent=`${file.file}: ${file.status==='imported'?file.accepted_rows+' rekod diterima':file.ocr_pages?file.ocr_pages+' halaman memerlukan OCR':file.status==='no_four_line_records'?'Tiada rekod empat baris':file.status}`;return p;}));
  }catch{
    $('#system-status').textContent='Pelayan belum disambungkan';
    $('#model-status').textContent='Jalankan Start-BinaPantun.cmd, kemudian buka http://127.0.0.1:5175.';
  }
}
function revisionFeedback() {
  const selected = Array.from(document.querySelectorAll('#results-page .review-list input:checked'),
    box => box.parentElement.textContent.trim());
  const keep = selected.length ? 'Kekalkan: ' + selected.join(', ') + '.' : '';
  return [keep, $('#revision-note').value.trim()].filter(Boolean).join(' ');
}
async function generate(again=false){
  if(busy)return;
  clearRefinement();
  const request=again?(state.generation?.idea ?? state.request):$('#request').value.trim();
  if(!request){$('#request-error').textContent='Sila masukkan tema atau maksud terlebih dahulu.';$('#request').focus();return;}
  $('#request-error').textContent='';state.request=request;busy=true;
  $('#finish-draft').disabled = true;
  $('#edit-button').disabled = true;
  const button=again?$('#regenerate-button'):$('#generate-button');const previous=button.innerHTML;button.disabled=true;button.textContent='Menyediakan draf…';button.setAttribute('aria-busy','true');
  try{
    const feedback = again ? revisionFeedback() : '';
    const response=await fetch('/api/generate',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({request,mode:state.mode,kerat:again?draftForm():state.kerat,previous:again?state.draft:'',feedback}),signal:AbortSignal.timeout(420000)});
    const result=await response.json();
    if(!response.ok)throw new Error(result.error||'Penjanaan gagal. Sila cuba lagi.');
    state.draft=result.poem;state.original=state.draft;state.generation={...result, idea:request};
    if (!again) state.cardTheme='';
    document.querySelectorAll('#results-page details, #edit-page details').forEach(panel => panel.open = false);
    $('#revision-note').value='';
    document.querySelectorAll('.review-list input').forEach(el=>el.checked=false);
    setPage('results');
    refreshStatus();
  }catch(error){
    const message=error.name==='TimeoutError'?'Model mengambil masa terlalu lama. Semak pelayan dan cuba lagi.':error.message||'Tidak dapat menghubungi pelayan.';
    (again?$('#generation-error'):$('#request-error')).textContent=message;
  }finally{
    $('#finish-draft').disabled = false;
    $('#edit-button').disabled = false;
    busy=false;button.disabled=false;button.innerHTML=previous;button.removeAttribute('aria-busy');}
}
function updateLineCount(){const n=$('#poem-editor').value.split('\n').filter(x=>x.trim()).length;$('#line-count').textContent=`${n} baris`;$('#line-count').style.color=n===draftForm()?'':'#a03d47';}
for (const input of document.querySelectorAll('[name="kerat"]')) {
  input.checked = Number(input.value) === state.kerat;
  input.addEventListener('change', () => { state.kerat = Number(input.value); save(); });
}

document.querySelectorAll('[name="mode"]').forEach(input=>input.addEventListener('change',()=>{state.mode=input.value;updateMode();save();}));
$('#request').addEventListener('input',()=>{state.request=$('#request').value;count();$('#request-error').textContent='';save();});
document.querySelectorAll('[data-example]').forEach(button=>button.addEventListener('click',()=>{const themes={'Budi bahasa':'Budi bahasa','Persahabatan':'Persahabatan','Alam semula jadi':'Alam semula jadi'};$('#request').value=state.mode==='tema'?themes[button.textContent]:button.dataset.example;state.request=$('#request').value;count();save();$('#request').focus();}));
$('#generate-form').addEventListener('submit',e=>{e.preventDefault();generate();});
$('#regenerate-button').addEventListener('click',()=>generate(true));
$('#edit-button').addEventListener('click',()=>setPage('edit'));
document.querySelectorAll('[data-go]').forEach(button=>button.addEventListener('click',()=>setPage(button.dataset.go)));
document.querySelectorAll('a[href="#cipta"]').forEach(link=>link.addEventListener('click',e=>{e.preventDefault();setPage('input');}));
$('#poem-editor').addEventListener('input',()=>{state.draft=$('#poem-editor').value;updateLineCount();$('#copy-status').textContent='';save();});
$('#reset-button').addEventListener('click',()=>{state.draft=state.original;$('#poem-editor').value=state.original;updateLineCount();$('#copy-status').textContent='Draf asal dipulihkan.';save();});
$('#copy-button').addEventListener('click',async()=>{const value=$('#poem-editor').value;if(!value.trim()){$('#copy-status').textContent='Masukkan pantun sebelum menyalin.';return;}try{await navigator.clipboard.writeText(value);$('#copy-status').textContent='✓ Pantun berjaya disalin.';}catch{$('#poem-editor').focus();$('#poem-editor').select();$('#copy-status').textContent='Teks dipilih. Tekan Ctrl+C (atau Command+C) untuk menyalin.';}});
$('#guide-open').addEventListener('click',()=>$('#guide-dialog').showModal());
$('#guide-close').addEventListener('click',()=>$('#guide-dialog').close());
$('#guide-dialog').addEventListener('click',e=>{if(e.target===$('#guide-dialog')){const r=e.target.getBoundingClientRect();if(e.clientX<r.left||e.clientX>r.right||e.clientY<r.top||e.clientY>r.bottom)e.target.close();}});
refreshStatus();


const motionButton = document.querySelector('.motion-toggle');
const reducedMotion = matchMedia('(prefers-reduced-motion: reduce)');
let choice;
try { choice = localStorage.getItem('wayang-motion'); } catch {}
function setMotion(enabled) {
  document.documentElement.dataset.wayang = enabled ? 'on' : 'off';
  motionButton.querySelector('.motion-label').textContent = enabled ? 'Jeda wayang' : 'Gerakkan wayang';
}
setMotion(choice !== 'off' && !reducedMotion.matches);
motionButton.addEventListener('click', () => {
  const enabled = document.documentElement.dataset.wayang !== 'on';
  setMotion(enabled);
  choice = enabled ? 'on' : 'off';
  try { localStorage.setItem('wayang-motion', choice); } catch {}
});
reducedMotion.addEventListener('change', event => {
  setMotion(!event.matches && choice !== 'off');
});


const stage = $('.wings');
function updateStage() {
  stage.classList.toggle('rest', document.hidden || $('#guide-dialog').open);
}
document.addEventListener('visibilitychange', updateStage);
$('#guide-open').addEventListener('click', updateStage);
$('#guide-dialog').addEventListener('close', updateStage);
updateStage();

const featuredPantun = [
  {theme:'Budi bahasa', meaning:'Budi yang baik akan sentiasa dikenang.', lines:[
    'Burung merbah di pohon jati,', 'Hinggap sejenak di tepi laman;',
    'Budi yang baik terpahat di hati,', 'Kekal dikenang sepanjang zaman.']},
  {theme:'Persahabatan', meaning:'Sahabat sejati sentiasa menemani kita ketika susah.', lines:[
    'Perahu kecil menuju seberang,', 'Membawa selasih di dalam peti;',
    'Sahabat datang ketika senang,', 'Yang tetap di sisi sahabat sejati.']},
  {theme:'Kasih ibu', meaning:'Kasih ibu tetap terasa walaupun anak jauh merantau.', lines:[
    'Meniti batas memetik selasih,', 'Singgah berteduh di pohon jati;',
    'Jauh merantau terkenang kasih,', 'Pesanan ibu tersemat di hati.']},
  {theme:'Kesabaran', meaning:'Usaha yang sabar akhirnya membuahkan hasil.', lines:[
    'Petik selasih di tepi desa,', 'Benih disemai di tepi perigi;',
    'Sabar menunggu sambil berusaha,', 'Pucuk sejengkal tumbuh meninggi.']},
  {theme:'Ilmu', meaning:'Ilmu yang dikongsi memberi manfaat kepada orang lain.', lines:[
    'Bunga melur di tepi taman,', 'Jatuh sekuntum di atas peti;',
    'Ilmu ditabur menjadi pedoman,', 'Sepatah pesan melekat di hati.']},
  {theme:'Pulang ke kampung', meaning:'Suasana kampung mengingatkan kita akan keluarga.', lines:[
    'Anak tempua terbang ke hulu,', 'Hinggap berteduh di pohon ara;',
    'Lama di kota memendam rindu,', 'Pulang bersua sanak saudara.']}
];
let shownPantun;
function featureNextPantun() {
  const key = 'bina-pantun-feature';
  let previous = shownPantun;
  try {
    const saved = localStorage.getItem(key);
    if (saved !== null) previous = Number(saved);
  } catch {}
  const choices = featuredPantun.map((_, i) => i).filter(i => i !== previous);
  shownPantun = choices[Math.floor(Math.random() * choices.length)];
  try { localStorage.setItem(key, String(shownPantun)); } catch {}
  const lines = featuredPantun[shownPantun].lines;
  document.querySelectorAll('#featured-poem .verse-line').forEach((el, i) => {
    const [, prefix, word, punctuation] = lines[i].match(/^(.*\s)(\S+?)([.,;!?]*)$/u);
    const ending = document.createElement('strong');
    ending.textContent = word;
    el.replaceChildren(prefix, ending, punctuation);
  });
}
featureNextPantun();
window.addEventListener('pageshow', event => { if (event.persisted) featureNextPantun(); });
document.querySelector('#use-ilham').addEventListener('click', () => {
  const poem = featuredPantun[shownPantun];
  const input = document.querySelector('#request');
  input.value = state.mode === 'tema' ? poem.theme : poem.meaning;
  input.dispatchEvent(new Event('input', {bubbles:true}));
  input.focus();
});

// The preview and the downloaded file use the same locally rendered PNG.
const cardThemes = [
  {id:'family', title:'Kasih keluarga', scene:'home', ink:'#403026', sky:'#e1b886', light:'#fff6e6', accent:'#80532f',
   words:'ibu bapa ayah emak mama abah mak keluarga anak nenek datuk ibubapa ibunda bondamu bonda kampung'.split(' ')},
  {id:'friends', title:'Persahabatan', scene:'boats', ink:'#183e48', sky:'#90c8c1', light:'#f6f6e8', accent:'#2f666a',
   words:'sahabat persahabatan kawan teman setiakawan berkawan sahabatku friendship friends'.split(' ')},
  {id:'longing', title:'Sayu', scene:'moon', ink:'#172944', sky:'#273e61', heading:'#f2e9cf', light:'#f5f4f0', accent:'#667d99',
   words:'sayu kesedihan bersedih berduka duka murung rindu merindui kerinduan rindukan perantau merantau berjauhan sepi sunyi sedih pilu kehilangan kenangan sendu mengenang teringat longing'.split(' ')},
  {id:'love', title:'Kasih sayang', scene:'flowers', ink:'#582f43', sky:'#e5afba', light:'#fff4ee', accent:'#934b65',
   words:'kasih sayang cinta mencintai percintaan kekasih tercinta menyayangi romantis love asmara kasihku'.split(' ')},
  {id:'learning', title:'Ilmu', scene:'book', ink:'#34334a', sky:'#cab5c6', light:'#fbf5ec', accent:'#6e5370',
   words:'ilmu guru cikgu murid pelajar sekolah pendidikan belajar membaca buku menuntut pelajaran universiti berilmu knowledge'.split(' ')},
  {id:'hope', title:'Harapan', scene:'sun', ink:'#3f4337', sky:'#e8bf81', light:'#fff8e8', accent:'#7d5936',
   words:'harapan berharap semangat usaha berusaha kejayaan cita impian berjaya tabah sabar kesabaran gigih ketabahan bangkit berani motivasi tekun'.split(' ')},
  {id:'nature', title:'Alam semula jadi', scene:'forest', ink:'#254739', sky:'#abcb9e', light:'#f7f7e9', accent:'#4c7257',
   words:'alam hutan sungai gunung laut pantai bumi flora fauna tumbuhan haiwan pokok pemuliharaan kelestarian pencemaran nature'.split(' ')},
  {id:'kindness', title:'Budi', scene:'jasmine', ink:'#46331a', sky:'#e7c27c', light:'#fff8e9', accent:'#805d2f',
   words:'budi berbudi terima jasa hormat sopan ikhlas kebaikan menolong membantu pekerti adab kesopanan dermawan'.split(' ')},
  {id:'heritage', title:'Warisan', scene:'songket', ink:'#273651', sky:'#dbc49a', light:'#fff7e9', accent:'#706047',
   words:'warisan budaya tradisi adat melayu songket wayang batik pusaka'.split(' ')}
];

const manualCardThemes = [
  {id:'klasik', title:'Klasik', scene:'boats', ink:'#192c49', sky:'#182943', heading:'#f2d695', light:'#fff8e9', accent:'#aa854d'},
  {id:'songket', title:'Songket', scene:'songket', ink:'#4c2132', sky:'#642a3b', heading:'#f9dfa3', light:'#fff6e7', accent:'#d7ae6c'},
  {id:'alam', title:'Alam', scene:'forest', ink:'#234635', sky:'#abc79b', light:'#faf7e7', accent:'#597957'},
  {id:'senja', title:'Senja', scene:'sun', ink:'#442a23', sky:'#efa269', light:'#fff3e5', accent:'#a65335'}
];

function automaticCardTheme(request) {
  const words = new Set((request || '').toLocaleLowerCase('ms').match(/\p{L}+/gu) || []);
  let best = manualCardThemes[0];
  let highest = 0;
  for (const theme of cardThemes) {
    const score = theme.words.filter(word => words.has(word)).length;
    if (score > highest) { best = theme; highest = score; }
  }
  return best;
}

// Draw wide, two-colour illustrations in a common 400 x 240 view box.
function drawCardScene(ctx, theme) {
  const {scene, sky, ink, light, accent} = theme;
  const fill = (d, colour) => { ctx.fillStyle = colour; ctx.fill(new Path2D(d)); };
  const stroke = (d, colour, weight=2) => { ctx.strokeStyle = colour; ctx.lineWidth = weight; ctx.stroke(new Path2D(d)); };
  const dot = (x,y,r,c) => {ctx.beginPath();ctx.arc(x,y,r,0,2*Math.PI);ctx.fillStyle=c;ctx.fill();};
  const repeatAt = (x,y,scale,draw) => {ctx.save();ctx.translate(x,y);ctx.scale(scale,scale);draw();ctx.restore();};
  ctx.save();
  ctx.translate(511, 10);
  ctx.scale(1.43, 1.33);
  ctx.lineCap = 'round';
  ctx.lineJoin = 'round';
  if (scene === 'flowers' || scene === 'jasmine') {
    stroke('M75 234 Q194 213 280 51 M168 198 Q135 155 144 111 M204 164 Q281 137 326 83',ink,3);
    const leaf=()=>{fill('M0 0 Q-6 -33 -46 -39 Q-37 -7 0 0Z',accent);stroke('M-4 -4 L-37 -31',sky,1.4);};
    repeatAt(190,178,.85,leaf);repeatAt(247,113,.7,leaf);repeatAt(145,148,.6,leaf);
    for (const [x,y,r] of [[277,55,1],[147,107,.72],[328,80,.65]]) repeatAt(x,y,r,()=>{
      for(let i=0;i<6;i++){ctx.rotate(Math.PI/3);fill('M0 0 Q-22 -11 -16 -31 Q-6 -45 3 -28 Q12 -13 0 0Z',scene==='jasmine'?light:'#fff0df');}
      dot(0,0,6,ink);dot(1,-1,3,sky);
    });
  } else if (scene === 'book') {
    dot(234,94,66,light);
    fill('M79 122 Q139 98 215 143 Q260 97 340 106 L327 183 Q265 178 215 208 Q147 169 75 183Z',ink);
    fill('M88 112 Q153 101 214 142 L214 198 Q148 158 86 172Z',light);
    fill('M219 141 Q267 103 332 98 L322 166 Q263 168 219 197Z',sky);
    stroke('M103 132 Q151 125 199 153 M101 145 Q155 140 199 166 M235 151 Q271 127 316 122 M235 165 Q270 142 312 137',accent,2);
  } else if (scene === 'songket') {
    for (let j=0;j<4;j++) for (let i=0;i<6;i++) repeatAt(53+i*55+(j%2)*27,40+j*49,1,()=>{
      stroke('M0 -21 L24 0 0 21 -24 0Z M0 -12 L14 0 0 12 -14 0Z',theme.heading || ink,1.5);
      fill('M0 -5 L6 0 0 5 -6 0Z',accent);
    });
  } else {
    dot(266,82,scene==='moon'?44:39,light);
    if(scene==='moon') {dot(283,67,42,sky);for(const [x,y] of [[149,55],[208,29],[320,46],[340,94]])dot(x,y,2,light);}
    fill('M0 175 Q51 150 86 162 Q127 182 172 155 Q215 125 263 141 Q307 159 350 121 Q376 102 402 109 L402 242 0 242Z',accent);
    fill('M0 203 Q62 177 119 184 Q183 191 243 166 Q306 146 402 163 L402 242 0 242Z',ink);
    if(scene==='home'){
      fill('M129 154 L186 109 249 146 249 178 129 178Z',light);
      fill('M105 157 L178 93 207 113 220 104 275 145 250 150 186 115 133 159Z',ink);
      fill('M183 143 H201 V178 H183Z M142 144 H157 V159 H142Z',accent);
      stroke('M136 176 V194 M241 176 V186 M203 178 L216 190',light,3);
    } else if (scene==='forest') {
      for(const [x,y,k] of [[195,166,.7],[248,154,1],[300,156,.8],[354,158,.64]])repeatAt(x,y,k,()=>{
        stroke('M0 9 V-54 M0 -17 L-20 -39 M0 -29 L20 -49',ink,5);
        fill('M-34 -37 Q-46 -58 -25 -65 Q-22 -85 -7 -81 Q9 -102 25 -77 Q48 -73 43 -53 Q53 -33 31 -28 Q13 -20 -2 -31 Q-20 -19 -34 -37Z',ink);
      });
    } else if (scene==='boats') {
      const boat=()=>{fill('M-46 0 Q-7 12 46 -3 Q28 22 -24 17Z',light);stroke('M0 4 V-43',light,2);fill('M-4 -40 L-32 0 -4 -3Z',light);};
      repeatAt(181,193,.8,boat);repeatAt(287,177,.63,boat);
    }
    if(scene!=='forest')stroke('M61 215 Q107 208 141 214 M226 204 Q255 199 281 202 M294 221 Q329 215 356 218',sky,1.6);
  }
  ctx.restore();
}
let cardVersion = 0;
let cardUrl;
let cardFile;

function wrapVerse(context, verse, width) {
  const rows = [];
  let row = '';
  for (const word of verse.trim().split(/\s+/u)) {
    const joined = row ? row + ' ' + word : word;
    if (context.measureText(joined).width <= width) { row = joined; continue; }
    if (row) rows.push(row);
    row = '';
    for (const letter of word) {
      if (row && context.measureText(row + letter).width > width) {
        rows.push(row);
        row = '';
      }
      row += letter;
    }
  }
  if (row) rows.push(row);
  return rows;
}

function drawPantunCard(text, kerat, theme, title) {
  const lines = text.split(/\r?\n/).map(line => line.trim()).filter(Boolean);
  const canvas = document.createElement('canvas');
  canvas.width = 1080;
  canvas.height = 1350;
  const ctx = canvas.getContext('2d');
  const {ink, light:paper, sky, accent} = theme;
  const gold = accent;
  ctx.fillStyle = paper;
  ctx.fillRect(0, 0, 1080, 1350);
  ctx.fillStyle = sky;
  ctx.fillRect(0, 0, 1080, 320);
  ctx.save();
  ctx.beginPath();
  ctx.rect(0, 0, 1080, 320);
  ctx.clip();
  drawCardScene(ctx, theme);
  const wash = ctx.createLinearGradient(506, 0, 640, 0);
  wash.addColorStop(0, sky);
  wash.addColorStop(1, sky + '00');
  ctx.fillStyle = wash;
  ctx.fillRect(506, 0, 134, 320);
  ctx.restore();
  ctx.fillStyle = theme.heading || ink;
  ctx.font = '500 24px Georgia, serif';
  ctx.fillText('Bina Pantun', 76, 93);
  let titleRows;
  for (let size = 66; size >= 30; size -= 2) {
    ctx.font = size + 'px Georgia, serif';
    titleRows = wrapVerse(ctx, title, 444);
    if (titleRows.length <= 2) break;
  }
  titleRows.forEach((row,i) => ctx.fillText(row, 74, 190 + i * 66));
  ctx.fillStyle = accent;
  ctx.fillRect(0, 320, 1080, 4);

  const split = Math.min(kerat / 2, lines.length);
  let groups, spacing, blockHeight;
  for (let size = 52; size >= 22; size -= 2) {
    ctx.font = size + 'px Georgia, serif';
    groups = lines.map(line => wrapVerse(ctx, line, 892));
    spacing = Math.ceil(size * 1.36);
    blockHeight = groups.reduce((sum, rows) => sum + rows.length * spacing, 0)
      + (lines.length > split ? 38 : 0);
    if (blockHeight <= 808) break;
  }
  if (blockHeight > 808) throw new Error('Pantun terlalu panjang untuk satu kad. Pendekkan teks atau kurangkan bilangan baris.');
  let y = 354 + (824 - blockHeight) / 2;
  ctx.textBaseline = 'top';
  groups.forEach((rows, i) => {
    if (i === split) {
      ctx.fillStyle = gold;
      ctx.fillRect(94, y + 10, 78, 3);
      y += 38;
    }
    ctx.fillStyle = ink;
    for (const row of rows) {
      ctx.fillText(row, 94, y);
      y += spacing;
    }
  });
  ctx.fillStyle = gold;
  ctx.fillRect(92, 1207, 896, 2);
  ctx.fillStyle = ink;
  ctx.font = '30px Georgia, serif';
  ctx.fillText('Bina Pantun', 92, 1242);
  ctx.textAlign = 'right';
  ctx.font = '24px Georgia, serif';
  ctx.fillText(lines.length + ' baris', 988, 1246);
  if (state.generation?.opening_reference_ids?.length) {
    const ids = state.generation.opening_reference_ids;
    const books = state.generation.references.filter(ref => ids.includes(ref.id))
      .map(ref => ref.sources[0]?.book || ref.sources[0]?.file).filter(Boolean);
    if (books.length) {
      ctx.textAlign = 'left';
      ctx.font = '20px Georgia, serif';
      ctx.fillText('Rujukan pembayang: ' + [...new Set(books)].join(' · '), 92, 1291, 896);
    }
  }
  return canvas;
}

function releaseCard() {
  cardVersion++;
  $('#share-preview').hidden = true;
  $('#share-preview').removeAttribute('src');
  $('#save-card').hidden = true;
  $('#save-card').removeAttribute('href');
  $('#share-file').hidden = true;
  $('#share-status').textContent = '';
  cardFile = undefined;
  if (cardUrl) URL.revokeObjectURL(cardUrl);
  cardUrl = undefined;
}

async function refreshCard() {
  if (state.page !== 'complete') return;
  releaseCard();
  const version = cardVersion;
  const preview = $('#share-preview');
  const idea = state.generation?.idea ?? state.request;
  const automatic = automaticCardTheme(idea);
  const manual = manualCardThemes.find(theme => theme.id === state.cardTheme);
  const theme = manual || automatic;
  const title = state.mode === 'tema' && idea.trim() && idea.trim().length <= 32
    ? idea.trim() : automatic.title === 'Klasik' ? 'Serangkap pantun' : automatic.title;
  $('#card-theme').value = manual?.id || '';
  $('#auto-theme-note').textContent = manual ? '' : 'Dipilih berdasarkan idea anda: ' + automatic.title;
  const text = state.draft.trim();
  $('#share-status').textContent = 'Menyediakan kad…';
  const kerat = draftForm();
  try {
    const canvas = drawPantunCard(text, kerat, theme, title);
    const blob = await new Promise(resolve => canvas.toBlob(resolve, 'image/png'));
    if (version !== cardVersion) return;
    if (!blob) throw new Error('Imej gagal disediakan. Cuba buka semula draf.');
    cardUrl = URL.createObjectURL(blob);
    preview.src = cardUrl;
    preview.alt = 'Kad pantun:\n' + text;
    preview.hidden = false;
    $('#save-card').href = cardUrl;
    $('#save-card').hidden = false;
    $('#share-status').textContent = '';
    if (typeof File === 'function' && navigator.share && navigator.canShare) {
      cardFile = new File([blob], 'bina-pantun.png', {type:'image/png'});
      $('#share-file').hidden = !navigator.canShare({files:[cardFile]});
    }
  } catch (error) {
    if (version === cardVersion) {
      preview.hidden = true;
      $('#share-status').textContent = error.message;
    }
  }
}
$('#share-file').addEventListener('click', async () => {
  if (!cardFile) return;
  try {
    await navigator.share({files:[cardFile], title:'Bina Pantun'});
  } catch (error) {
    if (error.name !== 'AbortError') $('#share-status').textContent = 'Pilih Simpan imej PNG untuk berkongsi secara manual.';
  }
});

const themePicker = $('#card-theme');
for (const theme of manualCardThemes) themePicker.add(new Option(theme.title, theme.id));
themePicker.addEventListener('change', () => {
  state.cardTheme = themePicker.value;
  save();
  refreshCard();
});

let refineVersion = 0;
let proposal = null;
function clearRefinement() {
  refineVersion++;
  proposal = null;
  $('#gemini-compare').hidden = true;
  $('#gemini-status').textContent = '';
  $('#gemini-refine').disabled = false;
}
$('#gemini-refine').addEventListener('click', async () => {
  if (busy || !state.draft.trim()) return;
  clearRefinement();
  const version = refineVersion;
  const baseline = state.draft;
  $('#gemini-refine').disabled = true;
  $('#gemini-status').textContent = 'Gemini sedang menyunting…';
  try {
    const response = await fetch('/api/refine', {
      method:'POST', headers:{'Content-Type':'application/json'},
      body:JSON.stringify({request:state.generation?.idea || state.request, mode:state.mode, kerat:draftForm(),
        previous:baseline, feedback:revisionFeedback(), preserve_opening:!!state.generation?.opening_from_reference}),
      signal:AbortSignal.timeout(70000)
    });
    const result = await response.json();
    if (version !== refineVersion || baseline !== state.draft) return;
    if (!response.ok) throw new Error(result.error || 'Permintaan Gemini gagal.');
    proposal = result;
    $('#gemini-before').textContent = baseline;
    $('#gemini-after').textContent = result.poem;
    $('#gemini-compare').hidden = false;
    $('#gemini-status').textContent = 'Pilih versi yang ingin digunakan.';
  } catch (error) {
    if (version === refineVersion) $('#gemini-status').textContent = error.name === 'TimeoutError'
      ? 'Gemini mengambil masa terlalu lama. Cuba lagi.' : error.message;
  } finally {
    if (version === refineVersion) $('#gemini-refine').disabled = false;
  }
});
$('#gemini-keep').addEventListener('click', () => {
  clearRefinement();
  $('.gemini-panel').open = false;
  $('#finish-draft').focus();
});
$('#gemini-accept').addEventListener('click', () => {
  if (!proposal || state.draft !== $('#gemini-before').textContent) return;
  state.draft = proposal.poem;
  state.generation = {...state.generation, refinement:proposal};
  clearRefinement();
  renderResults();
  save();
  $('.gemini-panel').open = false;
  $('#finish-draft').focus();
});

$('#new-pantun').addEventListener('click', () => {
  state.request = '';
  $('#request').value = '';
  $('#request-error').textContent = '';
  count();
  setPage('input');
});

$('#request').value = state.request;
updateMode();
count();
setPage(state.page, false);
