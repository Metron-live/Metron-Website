const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const test = require('node:test');

const root = path.resolve(__dirname, '..');
const page = fs.readFileSync(path.join(root, 'parent-interest.html'), 'utf8');
const home = fs.readFileSync(path.join(root, 'index.html'), 'utf8');
const legacyPage = fs.readFileSync(path.join(root, 'index-old.html'), 'utf8');
const form = page.match(/<form\b[^>]*id="parent-interest-form"[\s\S]*?<\/form>/)?.[0];
const existingAction = legacyPage.match(/<form\b[^>]*action="([^"]+)"[^>]*method="POST"/)?.[1];

const count = (source, expression) => (source.match(expression) || []).length;
const controlNames = (source) => [...source.matchAll(
    /<(?:input|select|textarea|button)\b[^>]*\bname="([^"]+)"/gi
)].map((match) => match[1]).sort();
const visibleText = (source) => source
    .replace(/<style[\s\S]*?<\/style>/gi, ' ')
    .replace(/<script[\s\S]*?<\/script>/gi, ' ')
    .replace(/<[^>]+>/g, ' ')
    .replace(/&amp;/g, '&')
    .replace(/\s+/g, ' ')
    .trim();

test('reuses the established form storage endpoint', () => {
    assert.ok(form, 'the parent interest form must exist');
    assert.equal(existingAction, 'https://formspree.io/f/xkogdvbl');
    assert.match(form, /action="https:\/\/formspree\.io\/f\/xkogdvbl"/);
    assert.match(form, /method="POST"/);
});

test('contains exactly two fields and the adult confirmation checkbox', () => {
    const allowedNames = [
        'adult_parent_confirmation',
        'athlete_age_band',
        'parent_or_guardian_email'
    ];
    const ageBands = [...form.matchAll(/<option\b[^>]*value="([^"]*)"/gi)]
        .map((match) => match[1]);

    assert.deepEqual(controlNames(form), allowedNames);
    assert.deepEqual(controlNames(page), allowedNames, 'controls must not exist outside the form');
    assert.equal(count(page, /<form\b/gi), 1);
    assert.equal(count(page, /<(?:input|select|textarea)\b/gi), 3);
    assert.equal(count(form, /<input\b[^>]*type="email"/gi), 1);
    assert.equal(count(form, /<select\b/gi), 1);
    assert.equal(count(form, /<input\b[^>]*type="checkbox"/gi), 1);
    assert.equal(count(form, /<input\b[^>]*type="(?:text|hidden|file)"/gi), 0);
    assert.equal(count(page, /<textarea\b/gi), 0);
    assert.equal(count(page, /\bcontenteditable\b/gi), 0);
    assert.equal(count(page, /\bform=["']parent-interest-form["']/gi), 0);
    assert.deepEqual(ageBands, ['', '13-15', '16-17']);
    assert.match(form, /name="parent_or_guardian_email"[^>]*type="email"[^>]*required/);
    assert.match(form, /name="athlete_age_band"[^>]*required/);
    assert.match(form, /name="adult_parent_confirmation"[^>]*type="checkbox"[^>]*required/);
    assert.doesNotMatch(form, /name="[^"]*(?:teen|athlete)_(?:name|email|school|photo)/i);
});

test('states the adult-only boundary and makes no date or access promise', () => {
    const text = visibleText(page);

    assert.match(text, /Metron is for ages 18 and over today, and it will remain 18\+ at launch\./);
    assert.match(text, /This list is only so we can tell a parent or guardian if that changes\./);
    assert.match(text, /There is no promised date\./);
    assert.match(text, /does not create an account, reserve access, or allow an athlete under 18 to use Metron\./);
    assert.match(text, /For adults only\. If you are under 18, do not submit this form\./);
    assert.match(text, /Enter your own email\. Do not enter your athlete's email address\./);
    assert.match(text, /Do not send an athlete's name, email, school, photo, or any other information\./);
});

test('is linked from the homepage callout and footer', () => {
    assert.equal(count(home, /href="\/parent-interest\.html"/g), 2);
    assert.match(home, /<aside class="parent-interest-callout"[\s\S]*?href="\/parent-interest\.html"/);
    assert.match(home, /<div class="footer-links">[\s\S]*?href="\/parent-interest\.html"/);
});

test('has no broken local links or assets', () => {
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
