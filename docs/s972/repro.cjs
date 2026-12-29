// WebKit repro: node repro.cjs <distDir> <outPrefix>
const { webkit, devices } = require('/usr/local/lib/node_modules/playwright')
const fs = require('fs'), path = require('path')
const dist = process.argv[2], out = process.argv[3] || 'shot'
const mime = { '.js':'text/javascript','.css':'text/css','.html':'text/html','.png':'image/png','.json':'application/json','.PNG':'image/png','.svg':'image/svg+xml','.woff2':'font/woff2' }
const base = { id:1, name:'Andrea', email:null, role:'member', disabled_modules:[], feature_role:'member', timezone:'America/Chicago', dark_mode:'light', must_change_password:false }
const dots=[...Array(14)].map((_,i)=>({date:'2026-12-'+(10+i),status:'yes'}))
const DAILY={date:'2026-12-28',days_to_baby:null,focus:null,chain:[1,2,3].map(i=>({id:'c'+i,label:'Habit '+i,time:'8am',streak:3,today_done:false,dots,at_risk:false})),next3:[1,2,3].map(i=>({id:'t'+i,title:'Task '+i,due_date:'',category:'Home'})),areas:['Faith','Family','Health','Work','Money','Home','Rest'].map(a=>({area:a,open:2,warning:null,week:dots.slice(0,7)})),two_min:[1,2,3,4].map(i=>({id:'q'+i,text:'Quick '+i}))}
const cases = {
  parent: { ...base, name:'Anthony', role:'admin' },
  guest:  { ...base, feature_role:'guest' },
  guest_force_pw: { ...base, feature_role:'guest', must_change_password:true },
}
;(async () => {
  const b = await webkit.launch()
  const res = {}
  for (const [name, me] of Object.entries(cases)) {
    for (const standalone of [false, true]) {
      const ctx = await b.newContext({ ...devices['iPhone 14 Pro Max'], viewport:{width:430,height:932}, hasTouch:true })
      const page = await ctx.newPage()
      await page.route('**/*', async route => {
        const u = new URL(route.request().url())
        if (u.pathname.startsWith('/api/v1/auth/me')) return route.fulfill({ json: me })
        if (u.pathname === '/api/v1/daily') return route.fulfill({ json: DAILY })
        if (u.pathname.startsWith('/api/v1/daily/baby') && me.feature_role==='guest') return route.fulfill({ status:403, json:{detail:"Guests can't see the baby log."} })
        if (u.pathname.startsWith('/api/')) return route.fulfill({ json: u.pathname.endsWith('s') ? [] : {} })
        let f = path.join(dist, u.pathname === '/' ? 'index.html' : u.pathname)
        if (!fs.existsSync(f) || fs.statSync(f).isDirectory()) f = path.join(dist, 'index.html')
        route.fulfill({ body: fs.readFileSync(f), contentType: mime[path.extname(f)] || 'text/html' })
      })
      if (standalone) await page.addInitScript(() => { Object.defineProperty(navigator, 'standalone', { get: () => true }) })
      const errs = []; page.on('pageerror', e => errs.push(String(e).slice(0,120)))
      for (const p of ['/', '/settings/account']) {
        await page.goto('http://x.test' + p, { waitUntil: 'networkidle' }).catch(()=>{})
        await page.waitForTimeout(500)
        const info = await page.evaluate(() => {
          const m = document.querySelector('main')
          const scroller = m || document.scrollingElement
          const cs = m && getComputedStyle(m)
          return { hasMain: !!m, sh: m?.scrollHeight, ch: m?.clientHeight, ov: cs?.overflowY, inline: m?.style.overflow, bodyH: document.body.scrollHeight, text: document.body.innerText.slice(0,40).replace(/\n/g,' ') }
        })
        let moved = null
        if (info.hasMain) {
          moved = await page.evaluate(() => { const m=document.querySelector('main'); m.scrollTop=300; const el=document.elementFromPoint(215,500); return m.scrollTop+' top='+(el?el.tagName+'.'+String(el.className).slice(0,40):'') })
        }
        res[`${name}${standalone?'+standalone':''} ${p}`] = { ...info, scrolledTo: moved, errs: errs.slice(0,2) }
        if (p === '/') await page.screenshot({ path: `${out}-${name}${standalone?'-sa':''}.png` })
      }
      await ctx.close()
    }
  }
  await b.close()
  for (const [k,v] of Object.entries(res)) console.log(k, JSON.stringify(v))
})()
