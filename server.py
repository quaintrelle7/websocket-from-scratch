from multiprocessing.connection import Client
import socket
import hashlib
import base64
import struct


def parse_websocket_frame(data):

    # First byte: FIN bit and opcode
    first_byte = data[0]

    print("first_byte: ", first_byte)

    fin_bit = (first_byte >> 7 ) & 1

    opcode_bits = (first_byte) & 0b00001111

    # Second byte: MASK bit and payload length
    second_byte = data[1]
    mask = (second_byte >> 7) & 1

    print("second_byte: ", second_byte)

    payload_len = second_byte & 0b01111111
    mask_offset = 2

    if not mask:
        print("Error: Mask not found in data. Closing connection.")
        return None, None, True

    # Determine where the masking key and payload data start
    mask_offset = 2
    print("First payload_len in Bytes?: ", payload_len)
    if payload_len == 126:
        # Payload length is in the next 2 bytes
        payload_len = struct.unpack("!H", data[2:4])[0]
        mask_offset=4
    elif payload_len == 127:
        payload_len = struct.unpack("!Q", data[2:10])[0]
        mask_offset = 10
    
    print("payload_len: ", payload_len)

    masking_key = data[mask_offset:mask_offset+4]

    payload_data_offset = mask_offset + 4

    if len(data) < payload_data_offset + payload_len:
         print("Incomplete frame received.")
         return None, None, False


    payload_data = data[payload_data_offset: payload_data_offset+payload_len]

    print("payload_data: ", payload_data)
    unmasked_data = bytearray()

    for i in range(len(payload_data)):
        unmasked_data.append(payload_data[i] ^ masking_key[i%4])


    return opcode_bits, unmasked_data, False
    


   
def create_websocket_frame(data, opcode=0x1):
    """Create a WebSocket frame
       Server frames are not Masked
       Opcode 0x1 is for a text frame.
    """

    # Encode the message data that is string to bytes 
    if isinstance(data, str):
        data = data.encode('utf-8')

    payload_len = len(data)
    frame_header = bytearray()

    # Set FIN bit to 1 and the opcode
    frame_header.append(0b10000000 | opcode)

    if payload_len <= 125:
        frame_header.append(payload_len)
    elif payload_len <= 65535:
        frame_header.append(126)
        frame_header.extend(struct.pack("!H", payload_len))
    else:
        frame_header.append(127)
        frame_header.extend(struct.pack("!Q", payload_len))

    return frame_header + data




def handle_client(client_socket):
    """Handle a  single client connection - performing a handshake"""

    print("New client connected, waiting for handshake.")

    # Read up to 1KB from the client connection, then interpret those bytes as a UTF-8 encoded string and store it in request_data
    """When a browser conneccts to server, it sends HTTP Upgrade request, 
    request_data will contain HTTP header text,
    which you can then parse to complete the WebSocket handshake.
        """
    request_data = client_socket.recv(1024).decode("utf-8")

    print(f"Received request data: {request_data}")

    headers = request_data.split("\r\n")

    sec_websocket_key = None

    for header in headers:
        if header.lower().startswith("sec-websocket-key"):
           sec_websocket_key = header.split(":")[1].strip()
           break

    if not sec_websocket_key:
        print("Error: Sec-WebSocket-Key not found in headers. Closing connection.")
        client_socket.close()
        return
    
    WEBSOCKET_MAGIC_STRING = "258EAFA5-E914-47DA-95CA-C5AB0DC85B11"

    combined_key = sec_websocket_key + WEBSOCKET_MAGIC_STRING

    print(f"Combined key: {combined_key}")

    """Convert combined_key to bytes using UTF-8.

    Compute the SHA-1 hash on those bytes.

    Return the raw binary hash (digest()). "HelloWorld"-> b'HelloWorld'- done by encode("utf-8")"""

    sha1_hash = hashlib.sha1(combined_key.encode("utf-8")).digest() #This gives raw binary hash

    sec_websocket_accept = base64.b64encode(sha1_hash).decode("utf-8") #This converts raw binary hash to base64 encoded string -> ASCII

    print(f"Sec-Websocket-Accept: {sec_websocket_accept}")

    response = (
        "HTTP/1.1 101 Switching Protocols\r\n"
        "Upgrade: websocket\r\n"
        "Connection: Upgrade\r\n"
        f"Sec-Websocket-Accept: {sec_websocket_accept}\r\n"
        "\r\n"
    )
    
    client_socket.send(response.encode("utf-8"))

    print("Handshake response sent. Connection upgraded to WebSocket!")
    print("Now listening for data frames...")
    print(f"Sec-WebSocket-Key: {sec_websocket_key}")


    #Data framing

    try:
        while True:
            data = client_socket.recv(4096)
            if not data:
                break
            print(f"Received data: {data}")

            opcode, payload, should_close = parse_websocket_frame(data)

            if should_close:
                break

            if opcode== 0x8:
                print("Client sent close frame. Closing connection.")
                # Respond with a close frame
                client_socket.send(create_websocket_frame(b'', opcode=0x8))
                break

            if opcode == 0x1:
                decoded_message = payload.decode('utf-8')

                response_message = f"Echo: {decoded_message} - From Sharayu ka Websocket"
                print(f"Sending to client: {decoded_message}")
                response_frame = create_websocket_frame(response_message)
                client_socket.send(response_frame)

    except ConnectionResetError:
        print("Client disconnected abruptly.")
    except Exception as e:
        print(f"An error occurred: {e}")
    finally:
        client_socket.close()
        print("Connection closed.")


def main():
    host = "127.0.0.1"
    port = 8000

    # Socket supports unix Internet protocol it create a new socket object
    # A socket is an endpoint for network communication.

    # AF_INET means IPv4 addresses - the socket will communicate over IPv4 addresses
    # SOCK_STREAM means TCP - Stream oriented protocol - connection oriented protocol - reliable delivery of data in order - TCP server

    server_socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)

    # “Allow this server socket to reuse the port right away after the program restarts, instead of waiting for the OS to release it.”
    server_socket.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)

    server_socket.bind((host, port))

    # 5 is the maximum number of connections that the server will queue
    server_socket.listen(5) 

    print(f"Server listening on ws://{host}:{port}/")

    try:
        while True:
            client_socket, addr = server_socket.accept()
            print(f"New client connected: {addr}")
            handle_client(client_socket)
    except KeyboardInterrupt:
        print("Server shutting down...")
    finally:
        server_socket.close()


if __name__ == "__main__":
    main()


