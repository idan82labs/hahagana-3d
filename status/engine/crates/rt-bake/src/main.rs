use rt_bake::{args::Args, bake, bench, finish, kernels, render};

fn main() {
    let a = Args::new();
    let r = match std::env::args().nth(1).as_deref() {
        Some("render") => render::render(&a),
        Some("info") => render::info(&a),
        Some("bench") => bench::bench(&a),
        Some("bake") => bake::bake(&a),
        Some("finish") => finish::finish(&a),
        Some("pack") => finish::pack(&a),
        Some("kernels") => {
            kernels::main();
            Ok(())
        }
        _ => {
            println!("{}", render::HELP);
            Ok(())
        }
    };
    if let Err(e) = r {
        eprintln!("rt-bake: {e}");
        std::process::exit(1);
    }
}
