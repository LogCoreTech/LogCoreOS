// node s986-all-shots.cjs <dist> <outDir>   (mock data only; no real family data)
const { webkit, devices } = require('/usr/local/lib/node_modules/playwright')
const fs = require('fs'), path = require('path')
const dist = process.argv[2], out = process.argv[3]
const mime = { '.js':'text/javascript','.css':'text/css','.html':'text/html','.png':'image/png','.json':'application/json','.svg':'image/svg+xml','.woff2':'font/woff2' }
const me = { id:1, name:'Anthony', email:null, role:'admin', disabled_modules:[], feature_role:'member', timezone:'America/Chicago', dark_mode:'light', must_change_password:false }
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

const fs2=require('fs')
;(async () => {
  const b = await webkit.launch()
  for (const w of [390,320]) {
    const ctx = await b.newContext({ ...devices['iPhone 14'], viewport:{width:w,height:844}, hasTouch:true })
    const page = await ctx.newPage()
    const posts=[]
    let night=false
    await page.route('**/*', async route => {
      const u = new URL(route.request().url()); const P = u.pathname
      if (route.request().method()==='POST' && P.endsWith('/baby/entries')) { posts.push(route.request().postDataJSON()); return route.fulfill({ json:{id:'x',status:'saved'} }) }
      if (P.startsWith('/api/v1/auth/me')) return route.fulfill({ json: me })
      if (P === '/api/v1/daily') return route.fulfill({ json: DAILY })
      if (P === '/api/v1/daily/baby') return route.fulfill({ json: card(false) })
      if (P.endsWith('/mod-store/active')) return route.fulfill({ json:{active:['daily','notes','journal','tasks','calendar','health']} })
      if (P.endsWith('/baby/entries')) return route.fulfill({ json:{entries:[]} })
      if (P.endsWith('/push-setting')) return route.fulfill({ json:{mode:'feeds'} })
      if (P.endsWith('/access-overview')) return route.fulfill({ json: ov })
      if (P.startsWith('/api/')) return route.fulfill({ json: P.endsWith('s') ? [] : {} })
      let f = path.join(dist, P === '/' ? 'index.html' : P)
      if (!fs.existsSync(f) || fs.statSync(f).isDirectory()) f = path.join(dist, 'index.html')
      route.fulfill({ body: fs.readFileSync(f), contentType: mime[path.extname(f)] || 'text/html' })
    })
    const errs=[]; page.on('pageerror', e => errs.push(String(e).slice(0,100)))
    await page.goto('http://x.test/', { waitUntil:'networkidle' }).catch(()=>{})
    await page.waitForTimeout(800)
    const shot = async n => { await page.screenshot({ path: `${out}/${n}-${w}.png` }) }
    const small = async tag => { const r = await page.evaluate(() => [...document.querySelectorAll('[data-testid=feed-sheet] button,[data-testid=feed-sheet] input')].map(e=>{const r=e.getBoundingClientRect();return [e.getAttribute('data-testid')||e.textContent.slice(0,12),Math.round(r.width),Math.round(r.height)]}).filter(x=>x[2]<44||x[1]<44)); console.log(tag,w,'small:',JSON.stringify(r)) }
    await page.click('[data-testid=log-feed]'); await page.waitForTimeout(600)
    await page.click('[data-testid=q-L]')
    await page.fill('[data-testid=minutes]','13')
    await page.click('[data-testid=then-bottle]')
    await page.fill('[data-testid=amount]','47.5')
    await page.fill('[data-testid=feed-note]','spit up a little, burped twice')
    await page.waitForTimeout(300)
    const tabH = await page.evaluate(() => document.querySelector('nav')?.getBoundingClientRect().height)
    const geo = tag => page.evaluate(() => { const g = t => { const e=document.querySelector(`[data-testid=${t}]`); const r=e.getBoundingClientRect(); return [Math.round(r.top),Math.round(r.bottom),Math.round(r.width),Math.round(r.height)] }; const bar=document.querySelector('[data-testid=feed-save]').parentElement.getBoundingClientRect(); const tb=[...document.querySelectorAll('nav')].map(n=>Math.round(n.getBoundingClientRect().top)); return {note:g('feed-note'),exact:g('exact-time'),readout:g('start-readout'),amount:g('amount'),minutes:g('minutes'),barTop:Math.round(bar.top),barBottom:Math.round(bar.bottom),tabTops:tb,vh:innerHeight} }).then(r=>console.log(tag,w,JSON.stringify(r)))
    await page.screenshot({ path: `${out}/amounts-${w}.png` })
    await page.evaluate(() => document.querySelector('[data-testid=amount]').scrollIntoView({block:'center'})); await page.waitForTimeout(200)
    await page.screenshot({ path: `${out}/amount-box-${w}.png` })
    await page.evaluate(() => document.querySelector('[data-testid=exact-time]').scrollIntoView({block:'center'})); await page.waitForTimeout(300)
    await geo('closed-mid'); await page.screenshot({ path: `${out}/time-closed-${w}.png` })
    await page.fill('[data-testid=exact-time]','23:40'); await page.waitForTimeout(300)
    await geo('open-mid'); await page.screenshot({ path: `${out}/time-set-yesterday-${w}.png` })
    await page.evaluate(() => scrollTo(0, document.body.scrollHeight)); await page.waitForTimeout(300)
    await geo('bottom'); await page.screenshot({ path: `${out}/bottom-${w}.png` })
    await small('sheet')
    if (w===390) {
      await page.evaluate(() => document.documentElement.classList.add('dark')); await page.waitForTimeout(300)
      await page.evaluate(() => document.querySelector('[data-testid=exact-time]').scrollIntoView({block:'center'})); await page.waitForTimeout(300)
      await page.screenshot({ path: `${out}/night-390.png` })
    }
    console.log('errs', errs.join('|'))
    await ctx.close()
  }
  await b.close()
})()
