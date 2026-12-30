// node s1035-sharing-shots.cjs <dist> <outDir>  (mock data only)
const { webkit, devices } = require('/usr/local/lib/node_modules/playwright')
const fs = require('fs'), path = require('path')
const dist = process.argv[2], out = process.argv[3]
const mime = { '.js':'text/javascript','.css':'text/css','.html':'text/html','.png':'image/png','.json':'application/json','.svg':'image/svg+xml' }
const DAILY={date:'2026-12-29',chain:[],next3:[],areas:[],two_min:[]}
const me = { id:1, name:'Anthony', email:null, role:'admin', disabled_modules:[], feature_role:'member', timezone:'America/Chicago', dark_mode:'light', must_change_password:false }
const users = [{ id:'h1', name:'Grandma', role:'member', feature_role:'guest', email:null, disabled:false }]
const hp = { sections:[{id:'baby_care',title:'Baby care',built:true},{id:'health',title:'Health',built:true}],
  members:[{id:'baby',name:'Elora',kind:'baby'},{id:'Anthony',name:'Anthony',kind:'adult'},{id:'Jaylin',name:'Jaylin',kind:'adult'}],
  helpers:[{id:'h1',name:'Grandma',active:true,sections:['baby_care','health'],health_members:['baby','Jaylin']}] }
;(async () => {
  const b = await webkit.launch()
  for (const w of [390,320]) {
    const ctx = await b.newContext({ ...devices['iPhone 14'], viewport:{width:w,height:844}, hasTouch:true })
    const page = await ctx.newPage()
    await page.route('**/*', async route => {
      const P = new URL(route.request().url()).pathname
      if (P === '/api/v1/daily') return route.fulfill({ json: DAILY })
      if (P.startsWith('/api/v1/auth/me')) return route.fulfill({ json: me })
      if (P.endsWith('/auth/admin/helpers')) return route.fulfill({ json: hp })
      if (P.endsWith('/auth/admin/users')) return route.fulfill({ json: { users } })
      if (P.endsWith('/admin/features')) return route.fulfill({ json:{roles:{member:{},guest:{}},modules:[]} })
      if (P.endsWith('/mod-store/active')) return route.fulfill({ json:{active:['daily','notes','journal','tasks','calendar','health']} })
      if (P.startsWith('/api/')) return route.fulfill({ json: P.endsWith('s') ? [] : {} })
      let f = path.join(dist, P === '/' ? 'index.html' : P)
      if (!fs.existsSync(f) || fs.statSync(f).isDirectory()) f = path.join(dist, 'index.html')
      route.fulfill({ body: fs.readFileSync(f), contentType: mime[path.extname(f)] || 'text/html' })
    })
    const errs=[]; page.on('pageerror', e => errs.push(String(e).slice(0,100)))
    await page.goto('http://x.test/settings/admin/users/h1', { waitUntil:'networkidle' }).catch(()=>{})
    await page.waitForTimeout(1000)
    const el = await page.$('[data-testid=health-picker]')
    if (el) await el.scrollIntoViewIfNeeded()
    await page.waitForTimeout(300)
    await page.screenshot({ path: `${out}/sharing-${w}.png` })
    console.log(w, 'picker:', !!el, 'errs:', errs.join('|'), 'sideways:', await page.evaluate(()=>document.documentElement.scrollWidth>innerWidth))
  }
  await b.close()
})()
