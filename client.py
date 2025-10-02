import socket
import base64
import os
import struct

def create_client_frame(data):

    """ Creates data to be sent to server.
    Client frames must be masked
    """

    if isinstance(data, str):
        data = data.encode('utf-8')

    payload_len = len(data)
    frame_header = bytearray()

    frame_header.append(0b10000001) #FIN bit is 1 and opcode is 1 (text)

    masking_key = os.urandom(4)

    """! → specifies byte order, size, and alignment.

    ! means network byte order (big-endian).

    Equivalent to > (big-endian), but ! is the convention for network protocols like WebSocket, TCP/IP.

    H → means unsigned short (2 bytes, 16-bit integer).

    H reads exactly 2 bytes from the data slice.

    Range: 0 to 65535."""

    if payload_len<=125:
        frame_header.append(0b10000000 | payload_len)
    elif payload_len<=65535:
        frame_header.append(0b10000000 | 126)
        frame_header.extend(struct.pack("!H", payload_len))
    else:
        frame_header.append(0b10000000 | 127)
        frame_header.extend(struct.pack("!Q", payload_len ))


    frame_header.extend(masking_key)

    masked_data = bytearray()

    for i in range(payload_len):
        masked_data.append(data[i] ^ masking_key[i%4])

    return frame_header + masked_data


def parse_server_frame(data):
    """
    Parses a WebSocket frame from the server.
    Server frames are NOT masked.
    """

    if(len(data)<2):
        return None, None

    first_byte = data[0]
    opcode = first_byte & 0b00001111

    second_byte = data[1]
    mask = (second_byte >> 7) & 1 # Should be 0 from server
    if mask:
        print("Error: Server frame is masked.")
        return None, None

    payload_offset = 2

    payload_len = second_byte & 0b01111111

    if payload_len==126:
        payload_len = struct.unpack("!H", data[2:4])[0]
        payload_offset=4
    elif payload_len==127:
        payload_len=struct.unpack("!Q", data[2:10])[0]
        payload_offset=10

    payload_data = data[payload_offset:payload_len+payload_offset]

    return opcode, payload_data

def main():
    HOST = '127.0.0.1'
    PORT = 8000

    # Create TCP socket
    client_socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        client_socket.connect((HOST, PORT))

        sec_websocket_key = base64.b64encode(os.urandom(16)).decode('utf-8')
        # WebSocket handshake request
        request = (
            "GET / HTTP/1.1\r\n"
            "Host: {host}:{port}\r\n"
            "Upgrade: websocket\r\n"
            "Connection: Upgrade\r\n"
            f"Sec-WebSocket-Key: {sec_websocket_key}\r\n"
            "Sec-WebSocket-Version: 13\r\n"
            "\r\n"
        ).format(host=HOST, port=PORT)

        # Send request
        client_socket.send(request.encode('utf-8'))

        # Receive response
        response = client_socket.recv(1024).decode('utf-8')
        # print(response.decode('utf-8'))

        if "101 Switching Protocols" not in response:
                print("Handshake failed. Exiting.")
                return

        print("Handshake successful. You can now send messages.")
        print("Type 'quit' to exit.")

        while True:
                message = input("> ")
                if message.lower() == 'quit':
                    break
                
                # Create and send a masked frame
                frame_to_send = create_client_frame(message)
                client_socket.send(frame_to_send)

                # Receive and parse the server's response
                response_data = client_socket.recv(4096)
                opcode, payload = parse_server_frame(response_data)
                
                if opcode == 0x1: # Text frame
                    print(f"Received from server: {payload.decode('utf-8')}")
                elif opcode == 0x8: # Close frame
                    print("Server closed the connection.")
                    break

    except Exception as e:
        print(f"An error occurred: {e}")
    finally:
        print("Closing connection.")
        client_socket.close()

if __name__=="__main__":
    main()