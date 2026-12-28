import assert from 'node:assert/strict';
import {chromium, devices} from '../pw/package/index.mjs';
import {writeFileSync} from 'node:fs';
import {fileURLToPath} from 'node:url';

const dir = new URL('.', import.meta.url);
const base = 'http://127.0.0.1:' + (process.argv[2] || 8796);
const engine = process.argv[3] || 'chrome';
const prefix = process.argv[4] === '16' ? '16' : '15';
const browser = await chromium.launchPersistentContext(fileURLToPath(new URL(prefix + '-teaching-media-' + engine + '-' + process.pid, dir)), {
  executablePath: engine === 'edge' ? 'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe'
    : 'C:/Program Files/Google/Chrome/Application/chrome.exe',
  headless: true, args: ['--use-fake-device-for-media-stream', '--use-fake-ui-for-media-stream',
    '--disable-background-networking', '--disable-component-update'],
  viewport: {width: 1420, height: 930},
});
const report = {engine, base, uploads: [], assignment: {}, media: {}, pageErrors: []};
const caseTitle = label => label + ' ' + engine + ' ' + process.pid;
const titleA = caseTitle('五批移动测试 A'), titleB = caseTitle('五批移动测试 B');
const path = name => fileURLToPath(new URL(prefix + '-teaching-media-' + engine + '-' + name, dir));

async function login(page, index) {
  await browser.clearCookies();
  await page.goto(base + '/portal/');
  await page.locator('#demo-list .demo-quick').nth(index).click();
  await page.locator('#home-panel:visible').waitFor();
  await page.goto(base + '/portal/teach-media');
  await page.locator('#display:visible').waitFor();
}
async function upload(page, index, category, name, buffer, mimetype) {
  await page.locator('#category').selectOption(category);
  await page.locator('#title').fill(name);
  const pending = page.waitForResponse(r => r.url().includes('/teach-media/upload?'));
  await page.locator('#upload').setInputFiles({name, mimeType: mimetype, buffer});
  const response = await pending;
  assert.equal(response.status(), 201, await response.text());
  const data = await response.json();
  await page.locator('#status').filter({hasText: '已归档 ' + name}).waitFor();
  assert.equal(data.bytes, buffer.length);
  report.uploads.push({index, category, id: data.id, bytes: data.bytes});
  return data;
}
async function ready(page, text) {
  await page.locator('#status').filter({hasText: text}).waitFor();
}

try {
  const page = browser.pages()[0];
  page.on('pageerror', error => report.pageErrors.push(error.message));
  const ct = await page.request.get(base + '/assets/teaching/ct-simulation.webm');
  const mri = await page.request.get(base + '/assets/teaching/mri-observation.webm');
  assert.equal(ct.status(), 200);
  assert.equal(mri.status(), 200);
  const first = await ct.body();
  const second = await mri.body();
  assert.notDeepEqual(first, second);

  await page.setViewportSize(devices['Pixel 7'].viewport);
  await login(page, 0);
  assert.equal(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), true);
  const studentA = await upload(page, 'A', 'assignment', titleA, first, 'video/webm');
  const privateA = await upload(page, 'A', 'practice', caseTitle('五批个人资料 A'), first, 'video/webm');
  await page.locator('#archive-list li').filter({hasText: studentA.title}).getByRole('button').click();
  await ready(page, studentA.title + '已就绪');
  await page.locator('#play-source').click();
  await page.getByRole('button', {name: '播放当前视频'}).waitFor();
  await page.locator('#seek-source:enabled').waitFor();
  await page.locator('#seek-source').focus();
  await page.keyboard.press('End');
  const advanced = await page.locator('#seek-source').inputValue();
  assert.ok(Number(advanced) > 0);
  await page.screenshot({path: path('mobile.png'), fullPage: true});

  await login(page, 1);
  assert.equal((await page.request.get(base + '/api/teach-media/file/' + studentA.id)).status(), 404);
  await upload(page, 'B', 'assignment', titleB, second, 'video/webm');

  await page.setViewportSize({width:1420,height:930});
  await login(page, 2);
  await page.locator('#submitter-filter:visible').waitFor();
  const filter = page.locator('#submitter');
  await page.locator('#archive-list li').filter({hasText:titleB}).waitFor();
  await filter.locator('option').filter({hasText:'学生体验 A'}).waitFor({state:'attached'});
  await filter.selectOption({label:'学生体验 A'});
  assert.equal(await page.locator('#archive-list li').filter({hasText: studentA.title}).count(), 1);
  assert.equal(await page.locator('#archive-list li').filter({hasText: titleB}).count(), 0);
  await filter.selectOption({label:'学生体验 B'});
  assert.equal(await page.locator('#archive-list li').filter({hasText: titleB}).count(), 1);
  assert.equal((await page.request.get(base + '/api/teach-media/file/' + privateA.id)).status(),404);
  const range = await page.request.get(base + '/api/teach-media/file/' + studentA.id, {headers:{Range:'bytes=0-11'}});
  assert.equal(range.status(), 206);
  assert.deepEqual(await range.body(), first.subarray(0, 12));
  report.assignment = {students: 2, teacherSeeBoth: true, teacherPrivateStatus: 404, studentPeerStatus: 404, partialRead: 206};
  await page.screenshot({path: path('teacher.png')});

  await page.locator('#sample').click();
  await ready(page, '本地 CT 示教视频已就绪');
  await page.locator('#layout').click();
  await page.locator('#active').selectOption('1');
  await page.locator('#mri-sample').click();
  await ready(page, '本地 MRI 示教视频已就绪');
  await page.locator('#freeze').click();
  await page.getByRole('button', {name:'恢复实时画面'}).waitFor();
  const bounds = await page.locator('#display').boundingBox();
  const drag = async (x1,y1,x2,y2) => {
    await page.mouse.move(bounds.x+bounds.width*x1, bounds.y+bounds.height*y1);
    await page.mouse.down();
    await page.mouse.move(bounds.x+bounds.width*x2, bounds.y+bounds.height*y2, {steps:6});
    await page.mouse.up();
  };
  await drag(.61,.28,.80,.57);
  await page.locator('#rotate').click();
  await page.locator('#play-source').click();
  await page.getByRole('button', {name:'播放当前视频'}).waitFor();
  await page.locator('#active').selectOption('0');
  await page.getByRole('button', {name:'暂停当前视频'}).waitFor();
  await page.locator('#title').clear();
  await page.locator('#region').click();
  const snapshot = page.waitForResponse(r => r.url().includes('/teach-media/upload?'));
  await drag(.54,.21,.91,.89);
  assert.equal((await snapshot).status(),201);
  await ready(page, '已归档 示教截图');
  report.media = {independentSources: true, independentPlayback: true, freezeAndAnnotation: true, cropSaved: true};
  await page.screenshot({path: path('comparison.png')});

  await page.locator('#active').selectOption('0');
  await page.locator('#camera').click();
  await page.locator('#capture-device option').nth(1).waitFor({state:'attached'});
  await ready(page, '已就绪');
  await page.locator('#active').selectOption('1');
  await page.locator('#camera').click();
  await ready(page, '已就绪');
  await page.locator('#sources li').nth(1).filter({hasText:/fake|摄像头|camera/i}).waitFor();
  const labels = await page.locator('#sources li').allTextContents();
  assert.ok(labels.every(label=>/fake|摄像头|camera/i.test(label)), JSON.stringify(labels));
  await page.locator('#title').fill(caseTitle('五批录音'));
  await page.locator('#duration').fill('3');
  await page.locator('#tracks').selectOption('all');
  page.on('response',async response=>{
    const url=new URL(response.url());
    if(url.pathname==='/api/teach-media/upload'&&url.searchParams.get('title')===caseTitle('五批录音')){
      const req=response.request();
      report.recordingUpload={status:response.status(),contentType:req.headers()['content-type'],bytes:req.postDataBuffer()?.length??0};
    }
  });
  await page.locator('#record').click();
  try { await ready(page, '已归档 '+caseTitle('五批录音')); } catch(error) { throw Error((await page.locator('#status').innerText())+' / '+error.message); }
  const {items} = await page.request.get(base + '/api/teach-media/catalog').then(r=>r.json());
  const recording = items.find(row => row.title === caseTitle('五批录音'));
  assert.ok(recording?.mime.startsWith('video/'));
  const media = await page.request.get(base + '/api/teach-media/file/' + recording.id);
  const captured = await media.body();
  assert.ok(captured.length > 20000);
  writeFileSync(path(recording.mime==='video/mp4'?'recorded.mp4':'recorded.webm'), captured);
  Object.assign(report.media, {fakeCapture: labels, recording: {mime:recording.mime, bytes:captured.length, seconds:3}});
  assert.deepEqual(report.pageErrors, []);
} catch (error) {
  report.failure = error.stack;
  process.exitCode = 1;
} finally {
  writeFileSync(path('result.json'), JSON.stringify(report, null, 2));
  console.log(JSON.stringify(report));
  await browser.close();
}
