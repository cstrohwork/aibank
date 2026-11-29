import test from 'node:test';
import assert from 'node:assert/strict';
import worker from './worker.mjs';

test('private dashboard serves restored public dashboard layout',async()=>{
 const root='https://dashboard.ainvestmentbank.ai/';
 assert.equal((await worker.fetch(new Request('https://alternate.invalid/'))).status,404);
 const response=await worker.fetch(new Request(root));
 assert.equal(response.status,200);
 assert.equal(response.headers.get('Cache-Control'),'no-store');
 const html=await response.text();
 assert.match(html,/<title>Worker Dashboard \| Capital Signal Intelligence<\/title>/);
 assert.match(html,/SEC filing backfill/);
 assert.match(html,/S&amp;P 1500 fundamentals/);
 assert.match(html,/Skunkworks/);
 assert.doesNotMatch(html,/https:\/\/www\.ainvestmentbank\.aihttps:\/\//);
});
