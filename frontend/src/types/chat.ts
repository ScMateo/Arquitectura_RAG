export type Source = {
  author: string;
  section: string;
  url: string;
  excerpt: string;
};

export type TokenUsage = {
  prompt_tokens: number;
  completion_tokens: number;
};

export type ChatRequest = {
  message: string;
  session_id?: string;
};

export type ChatResponse = {
  answer: string;
  sources: Source[];
  usage?: TokenUsage | null;
};

export type StreamEvent =
  | { type: "token"; content?: string | null }
  | { type: "sources"; sources?: Source[] | null }
  | { type: "done"; usage?: TokenUsage | null };

export type ChatRole = "user" | "assistant";

export type MessageStatus = "streaming" | "complete" | "stopped" | "error";

export type ChatMessage = {
  id: string;
  role: ChatRole;
  content: string;
  sources: Source[];
  usage?: TokenUsage | null;
  status: MessageStatus;
  createdAt: string;
};

export type Conversation = {
  sessionId: string;
  title: string;
  updatedAt: string;
  messages: ChatMessage[];
};
