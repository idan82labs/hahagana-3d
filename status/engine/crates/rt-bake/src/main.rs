use rt_bake::{args::Args, bake, bench, finish, kernels, probes, render, rooms, seen, test, view};

fn main() {
    let a = Args::new();
    let r = match std::env::args().nth(1).as_deref() {
        Some("render") => render::render(&a),
        Some("info") => render::info(&a),
        Some("bench") => bench::bench(&a),
        Some("bake") => bake::bake(&a),
        Some("check") => bake::check(&a),
        Some("test") => test::test(&a),
        Some("around") => bake::around(&a),
        Some("finish") => finish::finish(&a),
        Some("filter") => finish::trial(&a),
        Some("pack") => finish::pack(&a),
        Some("squeeze") => finish::squeeze(&a),
        Some("view") => view::view(&a),
        Some("rooms") => rooms::rooms(&a),
        Some("probes") => probes::probes(&a),
        Some("seen") => seen::seen(&a),
        Some("kernels") => {
            kernels::main();
            Ok(())
        }
        _ => {
            println!("{}\n\n{}", render::HELP, bake::HELP);
            Ok(())
        }
    };
    if let Err(e) = r {
        eprintln!("rt-bake: {e}");
        std::process::exit(1);
    }
}
