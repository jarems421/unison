//! Native combination kernel for `unison.routing.collective._combine_layers_dp` (Engineering 4.5, P9).
//!
//! It runs exactly the Python transition loop on rows the Python side has already prepared and
//! grouped: one state per packed occupancy key (two bits per movement class), score = previous
//! score + objective delta with the same floating-point operations in the same order, the first
//! state reaching a key keeps it unless a strictly higher score arrives, beam truncation keeps the
//! best `beam` states by a stable descending sort (equal scores keep insertion order), and the result
//! is the first state with the maximal final score. Paths are kept as parent pointers, not copied.
//!
//! The Python implementation stays the reference; tests compare the two on every objective. No
//! Python object is touched while this runs (ctypes releases the GIL); all inputs are owned copies.
//! A cancel token and a time limit are polled; stopping returns a status, never a partial answer.
//!
//! Engineering 4.6 (review C5, I3): the cancel token is an atomic this library allocates and frees
//! (`unison_token_*`), set from another thread through `unison_token_cancel`, so a cancellation is a
//! synchronised store and load, never a data race on a plain byte. Buffer lengths are passed
//! explicitly and checked against the offsets, and every value is bounded so the floating-point
//! scores stay exact. `unison_dp_abi` names this interface's version.

use std::collections::HashMap;
use std::sync::atomic::{AtomicU8, Ordering};
use std::time::{Duration, Instant};

/// Values a row may carry (seconds, pence, counts): far above any journey, and small enough that
/// sums over 64 layers stay exact in a 64-bit float.
const VALUE_BOUND: i64 = 1 << 40;
const ABI_VERSION: u32 = 2;

#[no_mangle]
pub extern "C" fn unison_dp_abi() -> u32 {
    ABI_VERSION
}

#[no_mangle]
pub extern "C" fn unison_token_new() -> *mut AtomicU8 {
    Box::into_raw(Box::new(AtomicU8::new(0)))
}

#[no_mangle]
pub unsafe extern "C" fn unison_token_cancel(token: *const AtomicU8) {
    if !token.is_null() {
        (*token).store(1, Ordering::Release);
    }
}

#[no_mangle]
pub unsafe extern "C" fn unison_token_free(token: *mut AtomicU8) {
    if !token.is_null() {
        drop(Box::from_raw(token));
    }
}

unsafe fn cancelled(token: *const AtomicU8) -> bool {
    !token.is_null() && (*token).load(Ordering::Acquire) != 0
}

const OK: i32 = 0;
const NO_STATES: i32 = 1;
const TIME: i32 = 2;
const CANCELLED: i32 = 3;
const INVALID: i32 = 4;

struct Layer {
    parent: Vec<u32>,
    choice: Vec<u32>,
}

#[no_mangle]
pub unsafe extern "C" fn unison_dp(
    n_layers: u32,
    n_classes: u32,
    n_rows_given: u64,   // length of the row arrays
    n_counts_given: u64, // length of the count arrays
    beam: u64,
    objective: u32, // 0 balanced, 1 fastest, 2 cheapest, 3 max_together
    dur: *const i64,
    last_layer: *const u32,
    layer_rows: *const u64,   // n_layers + 1 offsets into rows
    row_oi: *const u32,
    row_local: *const i64,
    row_delay: *const i64,
    row_fare: *const i64,
    row_counts: *const u64,   // n_rows + 1 offsets into counts
    count_class: *const u32,
    count_n: *const u32,
    time_limit_ms: u64,       // 0: none
    cancel: *const AtomicU8,
    out_choices: *mut u32,    // n_layers
    out_score: *mut f64,
    out_stats: *mut u64,      // transitions, states_max, states_cut, truncated
) -> i32 {
    let started = Instant::now();
    let limit = if time_limit_ms > 0 { Some(Duration::from_millis(time_limit_ms)) } else { None };
    let nl = n_layers as usize;
    let nc = n_classes as usize;
    if nl == 0 || beam == 0 || objective > 3 || nl > 64 {
        return INVALID;
    }
    let layer_rows = std::slice::from_raw_parts(layer_rows, nl + 1);
    if layer_rows[0] != 0 || layer_rows.windows(2).any(|w| w[1] < w[0]) {
        return INVALID;
    }
    let n_rows = layer_rows[nl] as usize;
    if layer_rows[nl] != n_rows_given {
        return INVALID;
    }
    let row_counts = std::slice::from_raw_parts(row_counts, n_rows + 1);
    if row_counts[0] != 0 || row_counts.windows(2).any(|w| w[1] < w[0]) {
        return INVALID;
    }
    let n_counts = row_counts[n_rows] as usize;
    if row_counts[n_rows] != n_counts_given {
        return INVALID;
    }
    let dur = std::slice::from_raw_parts(dur, nc);
    let last_layer = std::slice::from_raw_parts(last_layer, nc);
    let row_oi = std::slice::from_raw_parts(row_oi, n_rows);
    let row_local = std::slice::from_raw_parts(row_local, n_rows);
    let row_delay = std::slice::from_raw_parts(row_delay, n_rows);
    let row_fare = std::slice::from_raw_parts(row_fare, n_rows);
    let count_class = std::slice::from_raw_parts(count_class, n_counts);
    let count_n = std::slice::from_raw_parts(count_n, n_counts);
    if count_class.iter().any(|&c| c as usize >= nc) || count_n.iter().any(|&n| n == 0 || n > 64) {
        return INVALID;
    }
    let bounded = |xs: &[i64]| xs.iter().all(|&x| x > -VALUE_BOUND && x < VALUE_BOUND);
    if !bounded(row_local) || !bounded(row_delay) || !bounded(row_fare) || !bounded(dur) {
        return INVALID;
    }
    if last_layer.iter().any(|&l| l as usize >= nl) {
        return INVALID;
    }
    let words = (2 * nc + 63) / 64;
    let words = words.max(1);

    let mut stats = [0u64; 4];
    let mut history: Vec<Layer> = Vec::with_capacity(nl);
    // the empty state before the first layer
    let mut cur_keys: Vec<Vec<u64>> = vec![vec![0u64; words]];
    let mut cur_scores: Vec<f64> = vec![0.0];
    let mut polls: u64 = 0;

    for li in 0..nl {
        // poll at every layer as well as every 4096 transitions
        if cancelled(cancel) {
            return CANCELLED;
        }
        if let Some(l) = limit {
            if started.elapsed() > l {
                return TIME;
            }
        }
        // occupancy bits of classes some later layer still uses
        let mut later = vec![0u64; words];
        for c in 0..nc {
            if last_layer[c] as usize > li {
                later[(2 * c) / 64] |= 3u64 << ((2 * c) % 64);
            }
        }
        let (r0, r1) = (layer_rows[li] as usize, layer_rows[li + 1] as usize);
        let mut index: HashMap<Vec<u64>, u32> = HashMap::new();
        let mut keys: Vec<Vec<u64>> = Vec::new();
        let mut scores: Vec<f64> = Vec::new();
        let mut parent: Vec<u32> = Vec::new();
        let mut choice: Vec<u32> = Vec::new();
        for (si, occ) in cur_keys.iter().enumerate() {
            let base = cur_scores[si];
            for r in r0..r1 {
                polls += 1;
                if polls % 4096 == 0 {
                    if cancelled(cancel) {
                        return CANCELLED;
                    }
                    if let Some(l) = limit {
                        if started.elapsed() > l {
                            return TIME;
                        }
                    }
                }
                let mut inc: i64 = row_local[r];
                let mut key = occ.clone();
                for k in row_counts[r] as usize..row_counts[r + 1] as usize {
                    let c = count_class[k] as usize;
                    let n = count_n[k] as i64;
                    let w = (2 * c) / 64;
                    let sh = (2 * c) % 64;
                    let o = ((occ[w] >> sh) & 3) as i64;
                    let newo = if o + n < 2 { o + n } else { 2 };
                    key[w] = (key[w] & !(3u64 << sh)) | ((newo as u64) << sh);
                    let d = dur[c];
                    let mut oo = o;
                    for _ in 0..n {
                        inc += match if oo < 2 { oo } else { 2 } { 0 => 0, 1 => 2 * d, _ => d };
                        oo += 1;
                    }
                }
                for w in 0..words {
                    key[w] &= later[w];
                }
                let (delay, fare) = (row_delay[r] as f64, row_fare[r] as f64);
                let incf = inc as f64;
                let delta = match objective {
                    3 => incf - 0.05 * delay,
                    1 => -delay + 0.05 * incf,
                    2 => -10.0 * fare + 0.1 * incf - 0.2 * delay,
                    _ => incf - 1.2 * delay - 0.5 * fare,
                };
                let score = base + delta;
                match index.get(&key) {
                    Some(&ix) => {
                        if score > scores[ix as usize] {
                            scores[ix as usize] = score;
                            parent[ix as usize] = si as u32;
                            choice[ix as usize] = row_oi[r];
                        }
                    }
                    None => {
                        index.insert(key.clone(), keys.len() as u32);
                        keys.push(key);
                        scores.push(score);
                        parent.push(si as u32);
                        choice.push(row_oi[r]);
                    }
                }
            }
        }
        stats[0] += (cur_keys.len() * (r1 - r0)) as u64;
        stats[1] = stats[1].max(keys.len() as u64);
        let n = keys.len() as u64;
        if n > beam {
            stats[2] += n - beam;
            stats[3] = 1;
            let mut order: Vec<usize> = (0..keys.len()).collect();
            // stable: equal scores keep insertion order, as Python's sorted(..., reverse=True)
            order.sort_by(|&a, &b| scores[b].partial_cmp(&scores[a]).unwrap_or(std::cmp::Ordering::Equal));
            order.truncate(beam as usize);
            keys = order.iter().map(|&i| keys[i].clone()).collect();
            scores = order.iter().map(|&i| scores[i]).collect();
            parent = order.iter().map(|&i| parent[i]).collect();
            choice = order.iter().map(|&i| choice[i]).collect();
        }
        if keys.is_empty() {
            return NO_STATES;
        }
        history.push(Layer { parent, choice });
        cur_keys = keys;
        cur_scores = scores;
    }
    // the first state with the maximal final score
    let mut best = 0usize;
    for (i, &s) in cur_scores.iter().enumerate() {
        if s > cur_scores[best] {
            best = i;
        }
    }
    *out_score = cur_scores[best];
    let mut ix = best;
    for li in (0..nl).rev() {
        *out_choices.add(li) = history[li].choice[ix];
        ix = history[li].parent[ix] as usize;
    }
    for (i, v) in stats.iter().enumerate() {
        *out_stats.add(i) = *v;
    }
    OK
}
