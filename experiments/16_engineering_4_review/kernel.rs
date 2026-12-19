// Single objective, prepared E4 rows. Standalone review experiment only.
use std::{collections::HashMap,io::{self,Read},time::Instant};
struct Row { id: usize, local: usize, delay: usize, fare: usize, hits: Vec<(usize,usize)> }
#[derive(Clone)]
struct State { key:Vec<u64>, score:f64, path:[usize;12] }
fn main(){
    let mut text=String::new();
    io::stdin().read_to_string(&mut text).unwrap();
    let mut vals=text.split_whitespace().map(|x|x.parse::<usize>().unwrap());
    let mut take=||vals.next().unwrap();
    let (n,k,beam)=(take(),take(),take());
    let cls:Vec<_>=(0..k).map(|_|(take(),take())).collect();
    let layers:Vec<Vec<_>>=(0..n).map(|_|(0..take()).map(|_|Row{
        id:take(),local:take(),delay:take(),fare:take(),
        hits:(0..take()).map(|_|(take(),take())).collect()
    }).collect()).collect();
    let start=Instant::now();
    let mut states=vec![State{key:vec![0;k.div_ceil(32)],score:0.,path:[0;12]}];
    for (li,rows) in layers.iter().enumerate(){
        let mut map:HashMap<Vec<u64>,usize>=HashMap::new();
        let mut next:Vec<State>=Vec::new();
        let mut mask=vec![0;k.div_ceil(32)];
        for (i,&(_,last)) in cls.iter().enumerate(){
            if last>li { mask[i/32]|=3<<(2*(i%32)); }
        }
        let mut key=mask.clone();
        for s in &states{
            for r in rows{
                key.copy_from_slice(&s.key);
                let mut gain=r.local;
                for &(i,m) in &r.hits{
                    let (w,b)=(i/32,(i%32)*2);
                    let a=((key[w]>>b)&3) as usize;
                    key[w]+=(((a+m).min(2)-a) as u64)<<b;
                    gain+=cls[i].0 * (if a==0 && m==1 {0} else if a==1 {m+1} else {m});
                }
                for (x,y) in key.iter_mut().zip(&mask){ *x &= y; }
                let v=s.score+(gain as f64-1.2*r.delay as f64-0.5*r.fare as f64);
                if let Some(&j)=map.get(&key){
                    if v>next[j].score{
                        next[j].score=v;
                        next[j].path=s.path;
                        next[j].path[li]=r.id;
                    }
                }else{
                    map.insert(key.clone(),next.len());
                    let mut path=s.path;
                    path[li]=r.id;
                    next.push(State{key:key.clone(),score:v,path});
                }
            }
        }
        print!("{} ",next.len());
        drop(map);
        if next.len()>beam{
            next.sort_by(|a,b|b.score.total_cmp(&a.score));
            next.truncate(beam);
        }
        states=next;
    }
    assert_eq!(states.len(),1);
    println!("| {} {:?} {:.6}",states[0].score,&states[0].path[..n],start.elapsed().as_secs_f64());
}
