// node s986-shots.cjs <dist> <outDir>   (mock data only; no real family data)
const { webkit, devices } = require('/usr/local/lib/node_modules/playwright')
const fs = require('fs'), path = require('path')
const dist = process.argv[2], out = process.argv[3]
const mime = { '.js':'text/javascript','.css':'text/css','.html':'text/html','.png':'image/png','.json':'application/json','.svg':'image/svg+xml','.woff2':'font/woff2' }
const me = { id:1, name:'Andrea', email:null, role:'admin', disabled_modules:[], feature_role:'member', timezone:'America/Chicago', dark_mode:'light', must_change_password:false }
const dots=[...Array(14)].map((_,i)=>({date:'2026-12-'+(10+i),status:'yes'}))
const DAILY={date:'2026-12-29',days_to_baby:null,focus:null,chain:[1,2].map(i=>({id:'c'+i,label:'Habit '+i,time:'8am',streak:3,today_done:false,dots,at_risk:false})),next3:[1,2].map(i=>({id:'t'+i,title:'Task '+i,due_date:'',category:'Home'})),areas:['Faith','Family'].map(a=>({area:a,open:2,warning:null,week:dots.slice(0,7)})),two_min:[]}
const iso = m => new Date(Date.now()-m*60000).toISOString()
const timer = { id:'t1', started_at: iso(27), started_by:'Parent B', type:'L', type_since: iso(27), segments:[{type:'L',at:iso(27)}], minutes_by_type:{L:27} }
const card = (withTimer) => ({ now: iso(0), newborn:null, last_feed:{id:'f',at:iso(65),local_time:'8:40 AM',side:'L',label:'Left 12 min',minutes:12,ago:'1h 5m',ago_minutes:65,by:'Parent B',next_side:'R'},
  next_feed:null,last_diaper:{id:'d',at:iso(40),local_time:'9:05 AM',diaper:'wet',ago_minutes:40,ago:'40m',by:'Parent A'},sleeping:null,sleep_today_minutes:200,sleep_today:'3h 20m',last_sleep:null,wake_window:null,
  feeds_today:5,attempts_today:0,last_attempt:null,feed_timer: withTimer?timer:null,diapers_today:4,wet_today:3,dirty_today:1,pumps_today:0,pumped_oz_today:0,unit:'ml',feed_side_mode:'both',next_side:'R',pumped_today_text:'0',tummy_today_minutes:0,
  handoff:{head:'Parent B · Left 12 min · 1h 5m ago',sub:'Wet diaper 40m ago (Parent A) · Next: Right · Slept 3h 20m today'} })
const ov = { sections:[{id:'baby_care',title:'Baby care',built:true},{id:'calendar',title:'Calendar',built:true},{id:'health',title:'Health',built:true}],
  helpers:[{id:'h1',name:'Grandma',active:true,sections:['baby_care','calendar'],health_members:[]},{id:'h2',name:'Sitter',active:false,sections:['baby_care'],health_members:[]}],
  activity:[{who:'Grandma',text:'logged a wet diaper',at:iso(30)},{who:'Grandma',text:'logged a feed: Bottle 3 oz',at:iso(200)}] }
const shots = [['nt-1-today','/',{}],['nt-2-sheet','/',{open:true}],['nt-3-sheet-breast','/',{open:true,breast:true}]]
;(async () => {
  const b = await webkit.launch()
  for (const w of [390,320]) for (const [name,p,o] of shots) {
    if (name.startsWith('3')) continue
    const ctx = await b.newContext({ ...devices['iPhone 14'], viewport:{width:w,height:844}, hasTouch:true })
    const page = await ctx.newPage()
    if (o.night) await page.addInitScript(() => localStorage.setItem('baby-night-v1','on'))
    await page.route('**/*', async route => {
      const u = new URL(route.request().url())
      const P = u.pathname
      if (P.startsWith('/api/v1/auth/me')) return route.fulfill({ json: me })
      if (P === '/api/v1/daily') return route.fulfill({ json: DAILY })
      if (P === '/api/v1/daily/baby') return route.fulfill({ json: card(!!o.timer) })
      if (P.startsWith('/api/v1/daily/baby/feed-timer')) return route.fulfill({ json:{timer:o.timer?timer:null,suggest:'L'} })
      if (P.endsWith('/mod-store/active')) return route.fulfill({ json:{active:['daily','notes','journal','tasks','calendar','health']} })
      if (P.endsWith('/baby/entries')) return route.fulfill({ json:{entries:[]} })
      if (P.endsWith('/push-setting')) return route.fulfill({ json:{mode:'feeds'} })
      if (P.endsWith('/access-overview')) return route.fulfill({ json: ov })
      if (P.startsWith('/api/')) { if(!globalThis.__seen) globalThis.__seen=new Set(); if(!__seen.has(P)){__seen.add(P);console.error('API',P)} } if (P.startsWith('/api/')) return route.fulfill({ json: P.endsWith('s') ? [] : {} })
      let f = path.join(dist, P === '/' ? 'index.html' : P)
      if (!fs.existsSync(f) || fs.statSync(f).isDirectory()) f = path.join(dist, 'index.html')
      route.fulfill({ body: fs.readFileSync(f), contentType: mime[path.extname(f)] || 'text/html' })
    })
    const errs=[]; page.on('pageerror', e => errs.push(String(e).slice(0,100))); page.on('console', m => { if (m.type()==='error') errs.push(m.text().slice(0,300)) })
    await page.goto('http://x.test'+p, { waitUntil:'networkidle' }).catch(()=>{})
    await page.waitForTimeout(800)
    if (o.open) { await page.click('[data-testid=log-feed]'); await page.waitForTimeout(500); if (o.breast) { await page.click('[data-testid=q-L]'); await page.waitForTimeout(300) } }
    await page.screenshot({ path: `${out}/${name}-${w}.png`, fullPage: false })
    console.log(name, w, errs.join('|'))
    await ctx.close()
  }
  await b.close()
})()
