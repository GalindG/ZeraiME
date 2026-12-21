use std::io::{self, BufRead, BufReader, Read, Write};
use std::net::{TcpListener, TcpStream};
use std::time::Duration;

const HOST: &str = "127.0.0.1:18761";
const LIMITE: u64 = 2 * 1024 * 1024;

fn main() -> io::Result<()> {
    let servidor = TcpListener::bind(HOST)?;
    println!("Bloc Aero Azul · http://{HOST}/");
    for cliente in servidor.incoming().flatten() {
        std::thread::spawn(move || { let _ = responder(cliente); });
    }
    Ok(())
}

fn estadisticas(texto: &str) -> String {
    format!(r#"{{"words":{},"chars":{},"lines":{}}}"#,
        texto.split_whitespace().count(), texto.chars().count(), texto.lines().count())
}

fn enviar(s: &mut TcpStream, estado: &str, tipo: &str, datos: &[u8]) -> io::Result<()> {
    write!(s, "HTTP/1.1 {estado}\r\nContent-Type: {tipo}; charset=utf-8\r\nContent-Length: {}\r\n\
        Connection: close\r\nCache-Control: no-store\r\nX-Content-Type-Options: nosniff\r\n\
        Content-Security-Policy: default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; \
        connect-src 'self'; img-src data:; frame-ancestors 'none'; base-uri 'none'; form-action 'none'\r\n\r\n",
        datos.len())?;
    s.write_all(datos)
}

fn responder(mut stream: TcpStream) -> io::Result<()> {
    stream.set_read_timeout(Some(Duration::from_secs(4)))?;
    stream.set_write_timeout(Some(Duration::from_secs(4)))?;
    let mut reader = BufReader::new(&stream);
    let mut cabeceras = reader.by_ref().take(16384);
    let mut inicio = String::new();
    cabeceras.read_line(&mut inicio)?;
    let mut longitud = None;
    let mut host = false;
    let mut permitido = true;
    loop {
        let mut linea = String::new();
        if cabeceras.read_line(&mut linea)? == 0 { return Ok(()); }
        if linea == "\r\n" { break; }
        if let Some((nombre, valor)) = linea.trim().split_once(':') {
            let valor = valor.trim();
            match nombre.to_ascii_lowercase().as_str() {
                "content-length" => longitud = valor.parse::<u64>().ok(),
                "host" => host = valor == HOST,
                "origin" => permitido &= valor == format!("http://{HOST}"),
                "transfer-encoding" => permitido = false,
                _ => (),
            }
        }
    }
    if !host || !permitido { return enviar(&mut stream,"403 Forbidden","text/plain",b""); }
    match inicio.trim_end() {
        "GET / HTTP/1.1" | "GET /index.html HTTP/1.1" =>
            enviar(&mut stream,"200 OK","text/html",include_bytes!("index.html")),
        "POST /stats HTTP/1.1" => {
            let n = longitud.unwrap_or(LIMITE+1);
            if n > LIMITE {return enviar(&mut stream,"413 Payload Too Large","text/plain",b"");}
            let mut datos = vec![0;n as usize];
            reader.read_exact(&mut datos)?;
            match std::str::from_utf8(&datos) {
                Ok(texto) => enviar(&mut stream,"200 OK","application/json",estadisticas(texto).as_bytes()),
                Err(_) => enviar(&mut stream,"400 Bad Request","text/plain",b""),
            }
        }
        _ => enviar(&mut stream,"404 Not Found","text/plain",b""),
    }
}

#[test]
fn unicode_y_lineas() {
    assert_eq!(estadisticas("Hola 🌊\nAzul"),r#"{"words":3,"chars":11,"lines":2}"#);
    assert_eq!(estadisticas(""),r#"{"words":0,"chars":0,"lines":0}"#);
}
