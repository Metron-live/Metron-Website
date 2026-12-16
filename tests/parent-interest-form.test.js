const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const test = require('node:test');

const root = path.resolve(__dirname, '..');
const page = fs.readFileSync(path.join(root, 'parent-interest.html'), 'utf8');
const home = fs.readFileSync(path.join(root, 'index.html'), 'utf8');
const existingCapturePage = fs.readFileSync(path.join(root, 'index-old.html'), 'utf8');
const form = page.match(/<form\b[^>]*id="parent-interest-form"[\s\S]*?<\/form>/)?.[0];
const existingCaptureAction = existingCapturePage.match(/<form\b[^>]*action="([^"]+)"[^>]*method="POST"/)?.[1];

const namedControlNames = (source) => [...source.matchAll(
    /<(?:input|select|textarea|button)\b[^>]*\bname="([^"]+)"/gi
)].map((match) => match[1]).sort();

const count = (source, pattern) => (source.match(pattern) || []).length;
const visibleText = (source) => source
    .replace(/<style[\s\S]*?<\/style>/gi, ' ')
    .replace(/<script[\s\S]*?<\/script>/gi, ' ')
    .replace(/<[^>]+>/g, ' ')
    .replace(/&amp;/g, '&')
    .replace(/\s+/g, ' ')
    .trim();

test('uses the existing site capture mechanism', () => {
    assert.ok(form, 'parent interest form must exist');
    assert.equal(existingCaptureAction, 'https://formspree.io/f/xkogdvbl', 'existing capture endpoint changed');
    assert.match(form, new RegExp(`action="${existingCaptureAction.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')}"`));
    assert.match(form, /method="POST"/);
});

test('collects only parent email, age band, and adult confirmation', () => {
    const allowedControls = [
        'adult_parent_confirmation',
        'athlete_age_band',
        'parent_or_guardian_email'
    ];
    const ageBandValues = [...form.matchAll(/<option\b[^>]*value="([^"]*)"/gi)]
        .map((match) => match[1]);

    assert.deepEqual(namedControlNames(form), allowedControls, 'form must not expose any additional named controls');
    assert.deepEqual(namedControlNames(page), allowedControls, 'page must not attach named controls outside the visible form');
    assert.equal(count(page, /<form\b/gi), 1, 'page must contain exactly one form');
    assert.equal(count(page, /<(?:input|select|textarea)\b/gi), 3, 'page must contain exactly two fields plus the adult checkbox');
    assert.equal(count(page, /\bform=["']parent-interest-form["']/gi), 0, 'external controls must not attach to the form');
    assert.deepEqual(ageBandValues, ['', '13-15', '16-17'], 'age-band select must not expose other choices');
    assert.equal(count(form, /<input\b/gi), 2, 'form must have one email input and one checkbox');
    assert.equal(count(form, /<input\b[^>]*type="email"/gi), 1, 'form must have exactly one email input');
    assert.equal(count(form, /<input\b[^>]*type="text"/gi), 0, 'form must not accept a name or free text');
    assert.equal(count(form, /<select\b/gi), 1, 'form must have one age-band select');
    assert.equal(count(form, /<textarea\b/gi), 0, 'form must not accept free-form teen data');
    assert.equal(count(page, /<textarea\b/gi), 0, 'page must not expose a free-form teen data field');
    assert.equal(count(form, /\bcontenteditable\b/gi), 0, 'form must not expose another editable field');
    assert.equal(count(page, /\bcontenteditable\b/gi), 0, 'page must not expose another editable surface');
    assert.equal(count(form, /<input\b[^>]*type="hidden"/gi), 0, 'form must not add hidden data fields');
    assert.match(form, /name="parent_or_guardian_email"[^>]*type="email"[^>]*maxlength="254"[^>]*required/);
    assert.match(form, /name="athlete_age_band"[^>]*required/);
    assert.match(form, /<option value="13-15">13 to 15<\/option>/);
    assert.match(form, /<option value="16-17">16 to 17<\/option>/);
    assert.match(form, /name="adult_parent_confirmation"[^>]*type="checkbox"[^>]*required/);
    assert.doesNotMatch(form, /name="[^"]*(?:teen|athlete)_(?:name|email|school|photo)/i);
});

test('states the adult-only boundary without a date or access promise', () => {
    const text = visibleText(page);
    assert.match(text, /Metron is for ages 18 and over today, and it will remain 18\+ at launch\./);
    assert.match(text, /This list is only so we can tell a parent or guardian if that changes\./);
    assert.match(text, /There is no promised date\./);
    assert.match(text, /does not create an account, reserve access, or allow an athlete under 18 to use Metron\./);
    assert.match(text, /For adults only\. If you are under 18, do not submit this form\./);
    assert.match(text, /Use your own email and choose one age band\. Do not provide any other information about your athlete\./);
    assert.match(text, /We will use the parent or guardian email only for an age-eligibility update\./);
    assert.match(text, /Do not enter your athlete's email address\./);
    assert.match(text, /do not send an athlete's name, email, school, photo, or any other information\./i);
});

test('links the page from both the homepage and footer', () => {
    assert.ok(count(home, /href="\/parent-interest\.html"/g) >= 2, 'homepage and footer links are required');
    assert.match(home, /<aside class="parent-interest-callout"[\s\S]*?href="\/parent-interest\.html"/);
    assert.match(home, /<div class="footer-links">[\s\S]*?href="\/parent-interest\.html"/);
});

test('resolves every local link and asset on the parent interest page', () => {
    for (const match of page.matchAll(/\b(?:href|src)="([^"]+)"/g)) {
        const reference = match[1];
        if (/^(?:https?:|mailto:|tel:|data:|#)/i.test(reference)) continue;
        const target = reference.split(/[?#]/, 1)[0];
        const resolved = target === '/'
            ? path.join(root, 'index.html')
            : path.join(root, decodeURIComponent(target.replace(/^\//, '')));
        assert.ok(fs.existsSync(resolved), `missing local target: ${reference}`);
    }
});
