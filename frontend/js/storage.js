// What the phone remembers between visits: the nickname (so "play again" is one
// tap) and the id of the game in progress (so a reload or a locked screen does
// not lose it). localStorage can throw (private mode, storage disabled), and
// the game must still work without it.

const KEYS = { nickname: 'ng.nickname', difficulty: 'ng.difficulty', session: 'ng.session' };

function read(key) {
  try {
    return localStorage.getItem(key);
  } catch {
    return null;
  }
}

function write(key, value) {
  try {
    if (value === null) localStorage.removeItem(key);
    else localStorage.setItem(key, value);
  } catch {
    // Not remembering is fine.
  }
}

export const memory = {
  get nickname() { return read(KEYS.nickname) ?? ''; },
  set nickname(value) { write(KEYS.nickname, value); },
  get difficulty() { return read(KEYS.difficulty) ?? 'normal'; },
  set difficulty(value) { write(KEYS.difficulty, value); },
  get sessionId() { return read(KEYS.session); },
  set sessionId(value) { write(KEYS.session, value); },
};
