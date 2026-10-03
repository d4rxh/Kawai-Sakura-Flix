import CryptoJS from "crypto-js";

function u8ToWord(u8) {
  const words = [];
  for (let i = 0; i < u8.length; i++) {
    words[i >>> 2] |= (u8[i] & 0xff) << (24 - (i % 4) * 8);
  }
  return CryptoJS.lib.WordArray.create(words, u8.length);
}

function wordToU8(wordArray) {
  const words = wordArray.words;
  const sigBytes = wordArray.sigBytes;
  const u8 = new Uint8Array(sigBytes);
  for (let i = 0; i < sigBytes; i++) {
    u8[i] = (words[i >>> 2] >>> (24 - (i % 4) * 8)) & 0xff;
  }
  return u8;
}

if (!window.crypto) {
  window.crypto = {};
}

if (!window.crypto.getRandomValues) {
  window.crypto.getRandomValues = function(array) {
    for (let i = 0; i < array.length; i++) {
      array[i] = Math.floor(Math.random() * 256);
    }
    return array;
  };
}

if (!window.crypto.subtle) {
  const fakeSubtle = {
    async digest(algo, data) {
      const wa = u8ToWord(new Uint8Array(data));
      const hash = CryptoJS.SHA256(wa);
      return wordToU8(hash).buffer;
    },
    async importKey(format, keyData, algo, extractable, usages) {
      return { keyData: new Uint8Array(keyData), algo, usages };
    },
    async deriveBits(params, key, length) {
      const pass = u8ToWord(key.keyData);
      const salt = u8ToWord(new Uint8Array(params.salt));
      const derived = CryptoJS.PBKDF2(pass, salt, {
        keySize: length / 32,
        iterations: params.iterations || 1000,
        hasher: CryptoJS.algo.SHA256
      });
      return wordToU8(derived).buffer;
    },
    async decrypt(params, key, data) {
      const cipherWA = u8ToWord(new Uint8Array(data));
      const keyWA = u8ToWord(key.keyData);
      const ivWA = u8ToWord(new Uint8Array(params.iv));
      const cipherParams = CryptoJS.lib.CipherParams.create({ ciphertext: cipherWA });
      const decrypted = CryptoJS.AES.decrypt(cipherParams, keyWA, {
        iv: ivWA,
        mode: CryptoJS.mode.CBC,
        padding: CryptoJS.pad.Pkcs7
      });
      return wordToU8(decrypted).buffer;
    },
    async encrypt(params, key, data) {
      const dataWA = u8ToWord(new Uint8Array(data));
      const keyWA = u8ToWord(key.keyData);
      const ivWA = u8ToWord(new Uint8Array(params.iv));
      const encrypted = CryptoJS.AES.encrypt(dataWA, keyWA, {
        iv: ivWA,
        mode: CryptoJS.mode.CBC,
        padding: CryptoJS.pad.Pkcs7
      });
      return wordToU8(encrypted.ciphertext).buffer;
    }
  };

  try {
    Object.defineProperty(window.crypto, 'subtle', {
      value: fakeSubtle,
      writable: true,
      configurable: true
    });
  } catch (e) {
    window.crypto.subtle = fakeSubtle;
  }
}
