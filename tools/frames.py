"""Pack application fields for the line compiler. Bytes go to lane A's RX FIFO."""
import argparse


def bits(value, width, reverse=False):
    if not 0 <= value < 1<<width:
        raise ValueError(f"{value} does not fit {width} bits")
    s = f"{value:0{width}b}"
    return s[::-1] if reverse else s


def byte(x):
    return bits(x,8,True)


def serial(x):
    return "0"+byte(x)+"1"


def fields(profile, args):
    match profile, args:
        case "cec_poll", [address]:
            return bits(address,4)*2
        case ("step_burst"|"st7735_cmd"), [value]:
            return bits(value,8)
        case "tlc5620", [channel, gain, value]:
            return bits(channel,2)+bits(gain,1)+bits(value,8)
        case "rgb_spi", [r,g,b]:
            return bits(r,8)+bits(g,8)+bits(b,8)
        case "adns_write", [register, value]:
            return "1"+bits(register,7)+bits(value,8)
        case "sd_cmd", [command, argument]:
            body = "01"+bits(command,6)+bits(argument,32)
            crc = 0
            for bit in body:
                feedback = int(bit) ^ (crc >> 6)
                crc = ((crc << 1) & 127) ^ (9 if feedback else 0)
            return body+bits(crc,7)+"1"
        case "rc6_mode0", [address, command]:
            return bits(address,8)+bits(command,8)
        case "dshot300", [value, telemetry]:
            body = bits(value,11)+bits(telemetry,1)
            n = int(body,2)
            return body+bits((n^(n>>4)^(n>>8))&15,4)
        case "necir", [addr,cmd]:
            return byte(addr)+byte(addr^255)+byte(cmd)+byte(cmd^255)
        case "sirc12", [device,cmd]:
            return bits(cmd,7,True)+bits(device,5,True)
        case "rc5", [toggle,device,cmd]:
            return "11"+bits(toggle,1)+bits(device,5)+bits(cmd,6)
        case "wiegand26", [site,identifier]:
            body = bits(site,8)+bits(identifier,16)
            return str(body[:12].count("1")%2)+body+str(1-body[12:].count("1")%2)
        case "dali", [address,command]:
            return bits(address,8)+bits(command,8)
        case ("dmx_start"|"dmx_slot"|"onewire_write"|"rs485"), [value]:
            return byte(value)
        case "ws2812_pixel", [r,g,b]:
            return bits(g,8)+bits(r,8)+bits(b,8)
        case "sk6812_rgbw", [r,g,b,w]:
            return bits(g,8)+bits(r,8)+bits(b,8)+bits(w,8)
        case "apa102_word", [brightness,r,g,b]:
            return "111"+bits(brightness,5)+bits(b,8)+bits(g,8)+bits(r,8)
        case "p9813_word", [r,g,b]:
            data = [bits(v,8) for v in (b,g,r)]
            flags = "".join(s[:2] for s in data).translate(str.maketrans("01","10"))
            return "11"+flags+"".join(data)
        case "max7219", [register,data]:
            return "0000"+bits(register,4)+bits(data,8)
        case "mcp4921", [code]:
            return "0011"+bits(code,12)
        case "hc595", [data]:
            return bits(data,8)
        case "microwire_write", [addr,data]:
            return "101"+bits(addr,6)+bits(data,16)
        case "ps2_device", [data]:
            s = byte(data)
            return "0"+s+str(1-s.count("1")%2)+"1"
        case "lin_header", [ident]:
            bits(ident,6)
            a,b,c,d,e,f = map(int,bits(ident,6,True))
            return serial(85)+serial(ident | (a^b^c^e)<<6 | (1^b^d^e^f)<<7)
        case "midi_wire", [status,note,velocity]:
            if status>>4 not in (8,9) or max(note,velocity)>127:
                raise ValueError("use a Note Off or Note On status and two data bytes")
            return serial(status)+serial(note)+serial(velocity)
        case "sdi12", [char]:
            s = bits(char,7,True)
            return s+str(s.count("1")%2)
    raise ValueError(f"unknown frame or wrong field count for {profile}")


def pack(profile, *values):
    s = fields(profile,list(values))
    s += "0"*((-len(s))%8)
    return int(s,2).to_bytes(len(s)//8,"big")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("profile")
    cli.add_argument("values",nargs="+",type=lambda s:int(s,0))
    args = cli.parse_args()
    print(pack(args.profile,*args.values).hex(" "))
