// The phone's own location, asked for once.
//
// The browser's geolocation is the only source. It is asked for at the
// moment the owner asks, in the foreground, and it is never watched: there
// is no `watchPosition` here, and nothing is kept between requests.
//
// `maximumAge: 0` means the answer is a fresh reading rather than one the
// browser had cached.

/** Whether this browser can share a location at all. */
export function locationSupported() {
  return Boolean(navigator.geolocation);
}

/**
 * Read the position once.
 *
 * The promise settles with the reading, or with the reason it could not
 * be read — a refused permission, a timeout, or a browser that cannot
 * do it at all.
 */
export function readPosition({ timeout = 20000 } = {}) {
  return new Promise((resolve, reject) => {
    if (!navigator.geolocation) {
      reject(new Error('This browser cannot share a location.'));
      return;
    }
    navigator.geolocation.getCurrentPosition(
      (position) => {
        const coords = position.coords || {};
        resolve({
          latitude: coords.latitude,
          longitude: coords.longitude,
          accuracy: coords.accuracy || 0,
          captured_at: Date.now(),
          label: '',
          device: 'this phone',
        });
      },
      (error) => {
        const reason = error && error.message ? error.message : 'The location was refused.';
        reject(new Error(reason));
      },
      { enableHighAccuracy: true, timeout, maximumAge: 0 },
    );
  });
}
