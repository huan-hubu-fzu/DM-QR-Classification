`timescale 1ns/1ps
module texture_components #(
    parameter integer W=16,H=16,CELL=8,MIN_COUNT=6,
    parameter integer MIN_DENSITY_PERCENT=55,
    parameter integer PAD_CELLS=1
)
(
    input logic clk,rst_n,start,
    input logic [W*H-1:0]mask,
    output logic done,valid,
    output logic [8:0]x0,x1,
    output logic [7:0]y0,y1,
    output logic [15:0]score
);
    localparam integer N=W*H;
    localparam integer AW=$clog2(N);
    
    typedef enum logic [2:0] {IDLE,SEED,POP,NEIGHBOUR,EVALUATE,FINISH} state_t;
    state_t state;
    
    logic [N-1:0] seen;
    logic [AW-1:0] queue_mem [0:N-1];
                               
    integer seed,head,tail,current,direction,count;
    
    integer lo_x,lo_y,hi_x,hi_y,best_rank;
    
    integer nx,ny,idx,bw,bh,area,rank,dx,dy;                              
                               
    always_comb 
        begin
            nx=current%W;
            ny=current/W;
            
            case(direction)
                0: nx=nx-1;
                1: nx=nx+1;
                2: ny=ny-1;
                3: ny=ny+1;
            endcase;              
            
            idx=ny*W+nx;
            bw=hi_x - lo_x + 1;
            bh=hi_y - lo_y + 1;
            area=bw * bh;             
            
            dx=lo_x+hi_x-(W-1); 
            dy=lo_y+hi_y-(H-1);
            
            if(dx<0)
                dx=-dx;
            else
                dx=dx;
            
            if(dy<0)
                dy=-dy;
            else 
                dy=dy;
            
            rank=count*16-dx-dy;
        end
        
    always_ff @(posedge clk)
        begin
            if(!rst_n)
                begin
                    state <= IDLE;
                    done <= 0;
                    valid <= 0;
                    seen <= '0;
                    
                    seed <= 0;
                    head <= 0;
                    tail <= 0;
                    current <= 0;
                    direction <= 0;
                    count <= 0;
                    
                    lo_x <= 0;
                    lo_y <= 0;
                    hi_x <= 0;
                    hi_y <= 0;
                    best_rank <= -1;
                    
                    x0 <= 0;
                    x1 <= 0;
                    y0 <= 0;
                    y1 <= 0;
                    score <= 0;
                end
            else
                begin    
                    done <= 0;
                    case(state)
                        IDLE:
                            if(start)
                                begin
                                    seen <= '0;
                                    seed <= 0;
                                    best_rank <= -1;
                                    valid <= 0;
                                    score <= 0;
                                    
                                    x0 <= 0;
                                    x1 <= 0;
                                    y0 <= 0;
                                    y1 <= 0;
                                    state <= SEED;
                                end
                        SEED:
                            if(seed==N)
                                state <= FINISH;
                            else if(mask[seed] && !seen[seed])
                                begin
                                    seen[seed] <= 1;
                                    queue_mem[0] <= seed;
                                    head <= 0;
                                    tail <= 1;
                                    count <= 1;
                                    
                                    lo_x <= seed%W;
                                    hi_x <= seed%W;
                                    lo_y <= seed/W;
                                    hi_y <= seed/W;
                                    state <= POP;
                                end
                            else
                                seed <= seed + 1;        
                        POP:
                            if(head == tail)
                                state <= EVALUATE;
                            else
                                begin
                                    current <= queue_mem[head];
                                    head <= head + 1;
                                    direction <= 0;
                                    state <= NEIGHBOUR;
                                end
                        NEIGHBOUR:
                            begin
                                if(nx >= 0 && nx < W && ny >= 0 && ny < H)
                                    begin
                                        if(mask[idx] && !seen[idx])
                                            begin
                                                seen[idx] <= 1;
                                                queue_mem[tail] <= idx;
                                                tail <= tail + 1;
                                                count <= count + 1;
                                            
                                                if(nx < lo_x)
                                                    lo_x <= nx;
                                                if(nx > hi_x)
                                                    hi_x <= nx;            
                                                if(ny < lo_y)
                                                    lo_y <= ny;
                                                if(ny > hi_y)
                                                    hi_y <= ny; 
                                            end
                                    end
                                if(direction == 3)
                                    state <= POP;
                                else
                                    direction <= direction + 1;        
                            end
                        EVALUATE:
                            begin
                                if(count >= MIN_COUNT && 
                                    bw >= 3 && 
                                    bh >= 3 && 
                                    bw <= 2*bh && 
                                    bh <= 2*bw &&
                                    count*100 >= area*MIN_DENSITY_PERCENT &&
                                    area*100 <= N*60 &&
                                    rank > best_rank
                                    )
                                    begin
                                        valid <= 1;
                                        best_rank <= rank;
                                        score <= count;
                                        x0 <= (lo_x > PAD_CELLS) ? (lo_x-PAD_CELLS) * CELL : 0;
                                        y0 <= (lo_y > PAD_CELLS) ? (lo_y-PAD_CELLS) * CELL : 0;
                                        x1 <= (hi_x+PAD_CELLS+1 < W) ? (hi_x+PAD_CELLS+1) * CELL-1 : W*CELL-1;
                                        y1 <= (hi_y+PAD_CELLS+1 < H) ? (hi_y+PAD_CELLS+1) * CELL-1 : H*CELL-1;
                                    end
                                    seed <= seed + 1;
                                    state <= SEED;
                            end            
                        FINISH:
                            begin
                                done <= 1;
                                state <= IDLE;
                            end
                        default:
                            state <= IDLE;
                    endcase
                end                                
        end
endmodule