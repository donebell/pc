use std::io::{self, BufWriter, Read, Write};

/// Read raw mono 8 kHz PCM16 little-endian from stdin and write analysis CSV.
fn main() -> io::Result<()> {
    analyze(io::stdin().lock(), BufWriter::new(io::stdout().lock()))
}

fn analyze(mut input: impl Read, mut output: impl Write) -> io::Result<()> {
    writeln!(
        output,
        "end_sample,time_ms,power,background,start_threshold,hold_threshold,ready,tone_on,cooking_pulses,reminder_pulses,zero,event"
    )?;
    let mut detector = sense::Detector::new();
    let mut buffer = [0_u8; 1024];
    let mut low_byte = None;
    loop {
        let n = match input.read(&mut buffer) {
            Err(error) if error.kind() == io::ErrorKind::Interrupted => continue,
            result => result?,
        };
        if n == 0 {
            break;
        }
        for &byte in &buffer[..n] {
            if let Some(low) = low_byte.take() {
                // PCM16 -> signed 10-bit, matching the intended ADC input range.
                let sample = i16::from_le_bytes([low, byte]) / 64;
                if let Some(f) = detector.push(sample) {
                    writeln!(
                        output,
                        "{},{},{},{},{},{},{},{},{},{},{},{}",
                        f.end_sample,
                        u64::from(f.end_sample) * 1000 / u64::from(sense::SAMPLE_RATE),
                        f.power,
                        f.background,
                        f.start_threshold,
                        f.hold_threshold,
                        u8::from(f.ready),
                        u8::from(f.tone_on),
                        f.cooking_pulses,
                        f.reminder_pulses,
                        f.zero,
                        match f.event {
                            Some(sense::Event::Cooking) => "cooking",
                            Some(sense::Event::Reminder) => "reminder",
                            None => "",
                        }
                    )?;
                }
            } else {
                low_byte = Some(byte);
            }
        }
    }
    if low_byte.is_some() {
        return Err(io::Error::new(
            io::ErrorKind::UnexpectedEof,
            "PCM16 input ends with an incomplete sample",
        ));
    }
    output.flush()
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn silence_produces_csv_frames() {
        let mut output = Vec::new();
        analyze(&[0_u8; sense::WINDOW * 2][..], &mut output).unwrap();
        let csv = String::from_utf8(output).unwrap();
        assert_eq!(csv.lines().count(), 2);
        assert!(csv.lines().nth(1).unwrap().starts_with("128,16,0,"));
    }

    #[test]
    fn incomplete_sample_is_an_error() {
        let error = analyze(&[0_u8][..], Vec::new()).unwrap_err();
        assert_eq!(error.kind(), io::ErrorKind::UnexpectedEof);
    }

    #[test]
    fn csv_exposes_calibrated_zero() {
        let pcm: Vec<u8> = (0..sense::SAMPLE_RATE / 2)
            .flat_map(|_| (300_i16 * 64).to_le_bytes())
            .collect();
        let mut output = Vec::new();
        analyze(&pcm[..], &mut output).unwrap();
        let csv = String::from_utf8(output).unwrap();
        let header: Vec<_> = csv.lines().next().unwrap().split(',').collect();
        let zero_column = header.iter().position(|&name| name == "zero").unwrap();
        for line in csv.lines().skip(1) {
            let fields: Vec<_> = line.split(',').collect();
            assert_eq!(fields.len(), header.len());
            assert_eq!(fields[zero_column], "300");
            assert_eq!(fields[2], "0");
        }
    }

    fn recording(wav: &[u8], expected: &str, expected_ms: &str) {
        assert_eq!(&wav[..4], b"RIFF");
        assert_eq!(&wav[8..12], b"WAVE");
        let mut offset = 12;
        let mut pcm = None;
        let mut format_checked = false;
        while offset + 8 <= wav.len() {
            let size = u32::from_le_bytes(wav[offset + 4..offset + 8].try_into().unwrap()) as usize;
            let data = &wav[offset + 8..offset + 8 + size];
            match &wav[offset..offset + 4] {
                b"fmt " => {
                    assert_eq!(&data[..4], &[1, 0, 1, 0]); // PCM, mono
                    assert_eq!(u32::from_le_bytes(data[4..8].try_into().unwrap()), 8000);
                    assert_eq!(&data[14..16], &[16, 0]);
                    format_checked = true;
                }
                b"data" => pcm = Some(data),
                _ => {}
            }
            offset += 8 + size + (size % 2);
        }
        assert!(format_checked);
        let mut output = Vec::new();
        analyze(pcm.unwrap(), &mut output).unwrap();
        let csv = String::from_utf8(output).unwrap();
        let events: Vec<_> = csv
            .lines()
            .skip(1)
            .filter(|line| !line.ends_with(','))
            .collect();
        assert_eq!(events.len(), 1);
        let fields: Vec<_> = events[0].split(',').collect();
        assert_eq!(fields[1], expected_ms);
        assert_eq!(fields[11], expected);
    }

    #[test]
    fn cooking_recording() {
        recording(
            include_bytes!("../../tests/fixtures/beep0-8k.wav"),
            "cooking",
            "3532",
        );
    }

    #[test]
    fn reminder_recording() {
        recording(
            include_bytes!("../../tests/fixtures/beep1-8k.wav"),
            "reminder",
            "2664",
        );
    }
}
